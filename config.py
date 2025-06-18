import os
from dotenv import load_dotenv

load_dotenv()
HUGGING_FACE_TOKEN = os.getenv("HUGGING_FACE_TOKEN")
OUTPUT_DIR = "output"
INPUT_DIR = "input"