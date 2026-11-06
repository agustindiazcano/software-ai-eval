from pathlib import Path
def read_parent_cfg() -> str:
    return (Path(__file__).resolve().parent.parent / 'shared_config.ini').read_text().strip()
