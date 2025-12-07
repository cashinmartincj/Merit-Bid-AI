FROM python:3.13-bookworm

WORKDIR /app

COPY . .

RUN pip install -r requirements.txt

# Install Node.js and Tailwind
RUN apt-get update && apt-get install -y curl gnupg && \
    curl -fsSL https://deb.nodesource.com/setup_18.x | bash - && \
    apt-get install -y nodejs && \
    npm install -D tailwindcss

# Build Tailwind
RUN npx tailwindcss -i ./Scripts/input.css -o ./Scripts/static/tailwind.output.css

RUN chmod +x ./start.sh

EXPOSE 5001

CMD ["./start.sh"]
