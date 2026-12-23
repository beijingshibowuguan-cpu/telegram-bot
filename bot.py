import asyncio
import httpx
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# ================== 配置区域 ==================
TELEGRAM_TOKEN = "8955004094:AAGwMP2p4CqNfffVgZ4eSyDN_EoqpMwr9F8"
RUNNINGHUB_API_KEY = "14874544e4ff4612b8444a956f2fa0c8"
WORKFLOW_ID = "2135041960742645761"

IMAGE_NODE_ID = "19"
PROMPT_NODE_ID = "6"
# ==============================================

BASE_URL = "https://www.runninghub.ai"

async def upload_image(file_bytes: bytes, filename: str = "image.png") -> str:
    url = f"{BASE_URL}/task/openapi/upload"
    headers = {"Authorization": f"Bearer {RUNNINGHUB_API_KEY}"}
    files = {"file": (filename, file_bytes, "image/png")}
    data = {"apiKey": RUNNINGHUB_API_KEY, "fileType": "image"}

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(url, headers=headers, files=files, data=data)
        result = resp.json()
        print("上传结果:", result)
        if result.get("code") == 0:
            return result["data"]["fileName"]
        else:
            raise Exception(f"上传失败: {result}")

async def submit_task(file_name: str, prompt: str) -> str:
    url = f"{BASE_URL}/task/openapi/create"
    headers = {
        "Authorization": f"Bearer {RUNNINGHUB_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "apiKey": RUNNINGHUB_API_KEY,
        "workflowId": WORKFLOW_ID,
        "nodeInfoList": [
            {"nodeId": IMAGE_NODE_ID, "fieldName": "image", "fieldValue": file_name},
            {"nodeId": PROMPT_NODE_ID, "fieldName": "text", "fieldValue": prompt}
        ]
    }

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(url, headers=headers, json=payload)
        result = resp.json()
        print("提交任务结果:", result)
        if result.get("code") == 0:
            return result["data"]["taskId"]
        else:
            raise Exception(f"提交任务失败: {result}")

async def query_result(task_id: str, max_retries: int = 60) -> list:
    url = f"{BASE_URL}/openapi/v2/query"
    headers = {
        "Authorization": f"Bearer {RUNNINGHUB_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {"apiKey": RUNNINGHUB_API_KEY, "taskId": task_id}

    async with httpx.AsyncClient(timeout=30) as client:
        for i in range(max_retries):
            resp = await client.post(url, headers=headers, json=payload)
            result = resp.json()
            data = result.get("data", {})
            status = data.get("status") or data.get("taskStatus")
            print(f"第 {i+1} 次查询: {status}")

            if status in ["SUCCESS", "success"]:
                results = data.get("results") or data.get("output") or []
                if results:
                    return results
                if data.get("fileUrl"):
                    return [data["fileUrl"]]
                return []
            elif status in ["FAILED", "failed", "ERROR"]:
                raise Exception(f"任务失败: {data}")

            await asyncio.sleep(3)

    raise Exception("任务超时")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "你好！我是图生图机器人。\n\n"
        "使用方法：直接发送一张图片，并在图片说明里写上提示词。"
    )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "使用方法：\n1. 发送一张图片\n2. 在图片说明里写上效果描述\n3. 等待生成结果"
    )

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    prompt = message.caption or "high quality, detailed"
    await message.reply_text("收到图片，正在处理中，请稍等…")

    try:
        photo = message.photo[-1]
        file = await context.bot.get_file(photo.file_id)
        file_bytes = await file.download_as_bytearray()

        await message.reply_text("正在上传图片…")
        file_name = await upload_image(bytes(file_bytes))

        await message.reply_text("图片上传成功，正在生成…")
        task_id = await submit_task(file_name, prompt)

        results = await query_result(task_id)

        if not results:
            await message.reply_text("生成完成，但没有返回图片。")
            return

        for item in results:
            if isinstance(item, str):
                await message.reply_photo(item)
            elif isinstance(item, dict):
                url = item.get("url") or item.get("fileUrl") or item.get("image")
                if url:
                    await message.reply_photo(url)

        await message.reply_text("生成完成！")

    except Exception as e:
        await message.reply_text(f"出错了：{str(e)}")
        print("错误详情:", e)

def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    print("机器人已启动…")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
