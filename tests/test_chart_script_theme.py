import runpy
from pathlib import Path


def test_extra_charts_use_light_theme_when_generator_is_loaded_as_script():
    root = Path(__file__).resolve().parents[1]
    namespace = runpy.run_path(str(root / 'scripts/generate_charts.py'))
    files = namespace['build'](root, 'light')
    for name in ('domain_and_difficulty.svg', 'reliability_gap.svg', 'failure_taxonomy_and_funnel.svg'):
        assert 'stop-color="#FFFFFF"' in files[name], name
