"""Print the models your Groq key can use. Handy when one gets retired."""
import os

from dotenv import load_dotenv
from groq import Groq

load_dotenv()

client = Groq(api_key=os.getenv("GROQ_API_KEY"))
for model in client.models.list().data:
    print(model.id)
