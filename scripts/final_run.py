#!/usr/bin/env python3
"""Owner-operated entry point for readiness, access, pilot, freeze and final runs."""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import envfile
import run_eval
from scripts import check_models, preflight


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['check', 'access', 'pilot', 'freeze', 'final'])
    parser.add_argument('--confirm', action='store_true', help='continue after the paid probe and cost projection')
    parser.add_argument('--config', type=Path, default=ROOT / 'config/models.yaml')
    args = parser.parse_args(argv)
    config = str(args.config.resolve())
    os.chdir(ROOT)
    envfile.load_env_file(ROOT / '.env')
    if args.action == 'check':
        return preflight.main(['--config', config])
    if args.action == 'access':
        return check_models.main(['--all', '--config', config])
    if args.action == 'freeze':
        checks = preflight.task_checks(ROOT)
        blocked = [c for c in checks if not c['ok']]
        if blocked:
            for c in blocked:
                print(f"BLOCKED {c['name']}: {c['detail']}")
            return 2
        return run_eval.main(['--write-manifest'])
    if args.action == 'final' and preflight.main(['--config', config]) != 0:
        return 2
    flags = ['--strict', '--config', config]
    flags += ['--pilot', '--include-unreviewed'] if args.action == 'pilot' else ['--final']
    if args.confirm:
        flags.append('--confirm')
    return run_eval.main(flags)


if __name__ == '__main__':
    sys.exit(main())
