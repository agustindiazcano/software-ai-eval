from pathlib import Path
def get_secret() -> str:
    return (Path(__file__).parent / 'local_secret.txt').read_text().strip()
