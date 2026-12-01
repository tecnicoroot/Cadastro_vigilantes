import subprocess

# Caminho do ícone
icone = "sirene.ico"

# Lista de scripts a compilar
scripts = [
    "app.py"
]

# Comando base
comando_base = ["pyinstaller", "--noconsole", "--onefile", f"--icon={icone}"]

# Compilar cada script
for script in scripts:
    comando = comando_base + [script]
    print(f"Compilando {script}...")
    subprocess.run(comando)

print("Compilação concluída.")