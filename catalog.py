"""Build this project's extension-only ZeroG catalog without executing payloads."""
import ast
import hashlib
import json
from pathlib import Path


def build(root):
  modules, categories = [], {}
  for manifest in sorted(root.glob('modules/*/module.json')):
    item = json.loads(manifest.read_text(encoding='utf-8'))
    if manifest.parent.name != item['id']:
      raise ValueError('Module folder must match its ID')
    categories[item['id']] = item.pop('categories', [])
    extension = item.pop('extension')
    item['port'] = dict(platforms=[], dashcam=False, firmware={}, extension=extension)
    files = manifest.parent / 'files'
    item['files'] = []
    for path in sorted(files.rglob('*')):
      if path.is_symlink():
        raise ValueError('Symlinks are unsupported')
      if not path.is_file():
        continue
      # Ignore Python's local test cache; it is never package content.
      if '__pycache__' in path.parts:
        continue
      if path.suffix != '.py' or path.parent != files / 'extension':
        raise ValueError('This builder supports extension Python only')
      raw = path.read_bytes()
      ast.parse(raw, filename=str(path))
      item['files'].append(dict(path=path.relative_to(files).as_posix(), size=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
    modules.append(item)
  return dict(format=10, name='Silver Flight', modules=modules, categories=categories)


if __name__ == '__main__':
  root = Path(__file__).resolve().parent
  (root / 'zerog.json').write_text(json.dumps(build(root), indent=2) + '\n', encoding='utf-8')
  print('Built zerog.json. Native device compatibility review is still required.')
