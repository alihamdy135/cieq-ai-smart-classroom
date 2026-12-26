import json
from pathlib import Path
from numpy_full_control import NumpyPolicy
root=Path(__file__).resolve().parent
model=NumpyPolicy(root/'policy_manifest.json')
data=json.loads((root/'golden_vectors.json').read_text())
mis=0
for row in data['vectors']:
    mis += int(model.predict(row['observation']) != row['expected_action'])
print(json.dumps({'vectors_checked':len(data['vectors']),'action_mismatches':mis},indent=2))
assert len(data['vectors']) >= 1000 and mis == 0
