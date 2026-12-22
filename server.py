import os

import uvicorn
from dotenv import load_dotenv


def main():
    if os.getenv("MACHINE") == "gpu":
        from env_secrets import load_secrets

        load_secrets()
    else:
        load_dotenv()

    # has to come after the secrets, config.py reads the environment on import
    from main import app

    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
