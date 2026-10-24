import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI()  # reads OPENAI_API_KEY

prompt = "Saluda a un paciente en español sencillo y pregúntale cómo se siente hoy. Una sola frase."

for role, model_var in [("interviewer", "INTERVIEWER_MODEL"), ("judge", "JUDGE_MODEL")]:
    model = os.environ[model_var]
    response = client.responses.create(model=model, input=prompt)
    print(f"--- {role} ({model}) ---")
    print(response.output_text)
    print(response.usage)