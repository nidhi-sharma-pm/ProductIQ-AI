"""Create an allowlisted, reviewable copy for GitHub. Never stage, commit, push, or deploy."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

ROOT=Path(__file__).resolve().parents[1]
PRIVATE_REPORTS={'eda_report.md','eda_banking77_report.md','data_cleaning_report.md'}
BASE_FILES=['app.py','main.py','README.md','pyproject.toml','uv.lock','.python-version','.gitignore','.env.example','.streamlit/config.toml',
            'utils/styles.css','prompts/prd_generation_v1.txt','prompts/product_challenger_v1.txt',
            'data/raw/.gitkeep','data/processed/.gitkeep',
            'demo_data/README.md','demo_data/manifest.json','demo_data/complaints_cleaned.csv','demo_data/queries_cleaned.csv']


def publication_files(root=ROOT):
    root=Path(root)
    files={root/name for name in BASE_FILES if (root/name).is_file()}
    for folder,pattern in [('services','*.py'),('components','*.py'),('utils','*.py'),('pages','*.py'),('tests','*.py'),('scripts','*.py'),('prompts','*.txt'),('assets','*.svg')]:
        files.update((root/folder).glob(pattern))
    for name in ('us_states.geojson','README.md'):
        if (root/'assets'/name).is_file(): files.add(root/'assets'/name)
    files.update(path for path in (root/'docs').glob('*.md') if path.name not in PRIVATE_REPORTS)
    files.update((root/'docs').glob('*.example.toml'))
    return sorted(files)


def prepare_copy(destination,root=ROOT):
    root=Path(root).resolve(); destination=Path(destination).resolve()
    if destination==root or root in destination.parents:
        raise ValueError('Choose an empty output directory outside the project so private files cannot be included accidentally.')
    if destination.exists() and any(destination.iterdir()):
        raise ValueError('The output directory must be empty. Existing work will not be overwritten.')
    files=publication_files(root)
    required=['app.py','pyproject.toml','uv.lock','utils/styles.css','.streamlit/config.toml',
              'assets/logo.svg','assets/mark.svg','assets/us_states.geojson',
              'demo_data/complaints_cleaned.csv','demo_data/queries_cleaned.csv',
              'prompts/prd_generation_v1.txt','prompts/product_challenger_v1.txt']
    if any(not (root/name).is_file() for name in required):
        raise ValueError('A required deployment file is missing. Restore the entrypoint, lock, styles, prompts, assets, and demo datasets before copying.')
    for line in (root/'.env.example').read_text().splitlines():
        if line.strip().startswith('OPENAI_API_KEY=') and line.partition('=')[2].strip():
            raise ValueError('The example environment file must not contain a credential.')
    # Reject live-key-looking literals without echoing the matching text.
    for path in files:
        if path.is_symlink() or root not in path.resolve().parents:
            raise ValueError('Symlinks or files outside the project are not allowed in the public copy.')
        if path.suffix in {'.py','.md','.txt','.toml','.example'} or path.name=='.env.example':
            if re.search(rb'\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{24,}',path.read_bytes()):
                raise ValueError('A possible live API key was detected in an included file. Remove it before copying.')
    destination.mkdir(parents=True,exist_ok=True)
    manifest={}
    for path in files:
        relative=path.relative_to(root)
        target=destination/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(path,target)
        manifest[str(relative)]=hashlib.sha256(target.read_bytes()).hexdigest()
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:
        copied=prepare_copy(args.output)
    except ValueError as error:
        parser.error(str(error))
    print(f'Prepared {len(copied)} allowlisted files. Review this copy before publishing. No Git or deployment actions performed.')
