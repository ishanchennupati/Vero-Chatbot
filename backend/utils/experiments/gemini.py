import google.generativeai as genai
import os

genai.configure(api_key="AIzaSyBJkkjxVXQiyKBm-g6h1CtRssl8AZoJJsM")

for m in genai.list_models():
  if 'generateContent' in m.supported_generation_methods:
    print(m.name)
