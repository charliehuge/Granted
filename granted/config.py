import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    def __init__(self):
        self.anthropic_api_key = self._require("ANTHROPIC_API_KEY")
        self.tavily_api_key = self._require("TAVILY_API_KEY")
        self.output_dir = os.getenv("OUTPUT_DIR", "./outputs")

    def _require(self, key: str) -> str:
        value = os.getenv(key)
        if not value:
            raise ValueError(
                f"Missing required environment variable: {key}\n"
                f"Copy .env.example to .env and fill in your API keys.\n"
                f"See docs/tavily-setup.md for Tavily setup instructions."
            )
        return value
