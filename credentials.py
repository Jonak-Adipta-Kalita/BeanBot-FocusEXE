import os
from dotenv import load_dotenv

load_dotenv()
config = os.getenv

TOKEN = config("BOT_TOKEN")
SERVER_ID = int(config("SERVER_ID"))
SERVER_CHANNEL_ID = int(config("SERVER_CHANNEL_ID"))
IGNORED_VC_IDS = {
    int(x) for x in (config("IGNORED_VC_IDS") or "").split(",") if x.strip()
}
