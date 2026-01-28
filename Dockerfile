FROM python:3.12-slim

WORKDIR /workspaces/etsii

# Instalar dependencias del sistema
RUN apt-get update && apt-get install -y \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copiar requirements e instalar dependencias
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiar el código
COPY . .

# Puerto para adk web
EXPOSE 8000

# Comando por defecto
CMD ["adk", "web", "expense_tracker"]
