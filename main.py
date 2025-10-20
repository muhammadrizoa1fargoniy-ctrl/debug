# pdf_split_bot.py
import os
import asyncio
import tempfile
from pyrogram import Client, filters
from pyrogram.types import Message
from PyPDF2 import PdfReader, PdfWriter

# ========================
# CONFIGURATION (o'zingiz to'ldiring)
# ========================
BOT_TOKEN = "7405711886:AAGLQRzw1NUTNk5R5Om6qprQVDUpCi2Ha2U"     # ⬅️ @BotFather'dan olgan tokeningizni shu yerga qo'ying
API_ID = 29870863                      # ⬅️ my.telegram.org dan olgan API ID (agar kerak bo'lsa)
API_HASH = "116db32ee8f24433143be49aa8129cac"       # ⬅️ my.telegram.org dan olgan API HASH (agar kerak bo'lsa)

# Maksimal ruxsat etilgan kirish fayl hajmi (byte)
MAX_INPUT_SIZE = 200 * 1024 * 1024  # 200 MB

# Har bir chiqadigan fayl maksimum hajmi (byte)
PART_MAX_SIZE = 9 * 1024 * 1024     # 9 MB

# Har bir chiqadigan fayl minimal hajmi (byte)
MIN_PART_SIZE = 5 * 1024 * 1024     # 5 MB

# Session nomi
APP_NAME = "pdfsplit_bot"

# ========================
# BOT CLIENT
# ========================
app = Client(
    APP_NAME,
    bot_token=BOT_TOKEN,
    # agar userbot bilan birga ishlamoqchi bo'lsangiz, shu yerga api_id va api_hash qo'shishingiz mumkin:
    # api_id=API_ID, api_hash=API_HASH,
)


def ensure_pdf(filename: str) -> bool:
    return filename.lower().endswith(".pdf")


async def write_pdf_to_path(writer: PdfWriter, out_path: str):
    """Sync helper: yozish."""
    with open(out_path, "wb") as f_out:
        writer.write(f_out)


async def get_pdf_size_of_writer(writer: PdfWriter, tmpdir: str) -> int:
    """Writer ob'ektini vaqtinchalik yozib, uning hajmini qaytaradi."""
    tmp_check_path = os.path.join(tmpdir, "tmp_check.pdf")
    with open(tmp_check_path, "wb") as f_tmp:
        writer.write(f_tmp)
    size = os.path.getsize(tmp_check_path)
    os.remove(tmp_check_path)
    return size


async def split_pdf_by_size(input_path: str, part_min_size: int, part_max_size: int):
    """
    Variant 3 — aqlli bo'linish:
    - har bir part imkon qadar >= part_min_size bo'lsin
    - lekin part_max_size dan oshmasin
    - agar yagona sahifa > part_max_size bo'lsa, u alohida part sifatida qabul qilinadi
    - agar current < min va qo'shilgan sahifa bilan size > max bo'lsa, shu holatda
      partni (biroz katta bo'lishiga qaramay) chiqarib, juda ko'p juda kichik partlar hosil bo'lishining oldini oladi.
    """
    reader = PdfReader(input_path)
    num_pages = len(reader.pages)

    parts = []
    tmpdir = tempfile.mkdtemp(prefix="pdfsplit_")
    writer = PdfWriter()
    part_index = 1

    def write_current_and_reset(writer_obj, idx):
        out_path = os.path.join(tmpdir, f"part_{idx}.pdf")
        with open(out_path, "wb") as f_out:
            writer_obj.write(f_out)
        return out_path

    try:
        for p_idx in range(num_pages):
            # Add page to current writer
            writer.add_page(reader.pages[p_idx])

            # Measure size after adding this page
            try:
                size_after_add = await get_pdf_size_of_writer(writer, tmpdir)
            except Exception:
                # Agar o'qishda yoki yozishda xatolik bo'lsa, davom etish uchun fallback
                size_after_add = 0

            # CASE A: still below minimum -> keep collecting
            if size_after_add < part_min_size:
                # davom etamiz (yangi sahifa qo'shamiz)
                continue

            # CASE B: between min and max -> good to finalize
            if part_min_size <= size_after_add <= part_max_size:
                out = write_current_and_reset(writer, part_index)
                parts.append(out)
                part_index += 1
                writer = PdfWriter()
                continue

            # CASE C: size_after_add > max
            if size_after_add > part_max_size:
                # If only one page in writer -> single page is too big but must be accepted
if len(writer.pages) == 1:
                    out = write_current_and_reset(writer, part_index)
                    parts.append(out)
                    part_index += 1
                    writer = PdfWriter()
                    continue
                else:
                    # More than one page: try popping last page to see previous size
                    last_page = writer.pages.pop()  # remove last page
                    # measure previous writer size by writing temp
                    try:
                        prev_size = await get_pdf_size_of_writer(writer, tmpdir)
                    except Exception:
                        prev_size = 0

                    # If previous size >= min and <= max -> finalize previous, start new with last_page
                    if prev_size >= part_min_size and prev_size <= part_max_size:
                        out = write_current_and_reset(writer, part_index)
                        parts.append(out)
                        part_index += 1
                        # start new writer with last_page
                        writer = PdfWriter()
                        writer.add_page(last_page)
                        # continue loop; the newly started writer may be small, will be processed in next iterations
                        continue
                    else:
                        # previous size < min (we have risk of tiny part). To avoid creating tiny part,
                        # we'll include last_page as well and accept that this part may exceed max.
                        # (This reduces number of tiny parts.)
                        # So: re-add last_page to writer and finalize as-is.
                        writer.add_page(last_page)
                        out = write_current_and_reset(writer, part_index)
                        parts.append(out)
                        part_index += 1
                        writer = PdfWriter()
                        continue

        # After loop, if writer has remaining pages, finalize them
        if len(writer.pages) > 0:
            # measure final size
            try:
                final_size = await get_pdf_size_of_writer(writer, tmpdir)
            except Exception:
                final_size = 0
            # If final_size == 0 (unlikely) we still write
            out = write_current_and_reset(writer, part_index)
            parts.append(out)

        return parts, tmpdir
    except Exception as e:
        # In case of umummiy xato, tozalab qaytamiz
        try:
            if os.path.exists(tmpdir):
                for f in os.listdir(tmpdir):
                    try:
                        os.remove(os.path.join(tmpdir, f))
                    except Exception:
                        pass
                try:
                    os.rmdir(tmpdir)
                except Exception:
                    pass
        except Exception:
            pass
        raise e


@app.on_message(filters.private & filters.command("start"))
async def start_handler(client: Client, message: Message):
    await message.reply_text(
        "Salom! Men PDF fayllarni 5–9 MB oralig‘ida bo‘lib beruvchi botman.\n\n"
        "PDF yuboring (maks 200 MB). Men sahifa-sahifa bo‘lib, sizga partlarga ajratib yuboraman."
    )


@app.on_message(filters.private & filters.document)
async def doc_handler(client: Client, message: Message):
    doc = message.document
    filename = doc.file_name or "file.pdf"
    filesize = doc.file_size or 0

    # tekshiruvlar
    if not ensure_pdf(filename):
        await message.reply_text("Iltimos, PDF formatdagi fayl yuboring (.pdf).")
        return

    if filesize > MAX_INPUT_SIZE:
        await message.reply_text("Kechirasiz, maksimal fayl hajmi 200 MB dan oshmasligi kerak.")
        return

    # Xabar beramiz
    msg = await message.reply_text("Faylingiz qabul qilindi. Yuklanmoqda va qayta ishlanmoqda...")
# yuklab olish va bo'lish
    tmpdir = None
    try:
        with tempfile.TemporaryDirectory(prefix="pdf_in_") as td:
            in_path = os.path.join(td, filename)
            # bot orqali yuklab olamiz
            await client.download_media(message=message, file_name=in_path)

            # split funksiyasini chaqiramiz (aqlli Variant 3 bilan)
            parts, work_tmpdir = await split_pdf_by_size(in_path, MIN_PART_SIZE, PART_MAX_SIZE)
            tmpdir = work_tmpdir

            # parts ro'yxatini yuboramiz
            if not parts:
                await msg.edit("Qayta ishlashda xatolik yuz berdi yoki bo'linadigan sahifa topilmadi.")
                return

            await msg.edit(f"{len(parts)} ta qism tayyorlandi. Yuborilmoqda...")

            for idx, part_path in enumerate(parts, start=1):
                # nomini o'zgartiramiz: original nomga asoslangan
                base_name = os.path.splitext(filename)[0]
                part_name = f"{base_name}_part_{idx}.pdf"
                # yuborish
                await client.send_document(
                    chat_id=message.chat.id,
                    document=part_path,
                    caption=f"{part_name} ({idx}/{len(parts)})"
                )

            await msg.edit("Barcha qismlar yuborildi ✅. Vaqtinchalik fayllar o'chirildi.")
    except Exception as e:
        await msg.edit(f"Xatolik yuz berdi: {e}")
    finally:
        # tmpdir ichidagi fayllar va folderlar tozalanadi
        try:
            if tmpdir and os.path.exists(tmpdir):
                for f in os.listdir(tmpdir):
                    try:
                        os.remove(os.path.join(tmpdir, f))
                    except Exception:
                        pass
                try:
                    os.rmdir(tmpdir)
                except Exception:
                    pass
        except Exception:
            pass


if name == "main":
    print("Bot ishga tushmoqda...")
    app.run()