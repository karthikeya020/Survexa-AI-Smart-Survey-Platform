with open('fastapi_app.py', 'r', encoding='utf-8') as f:
    text = f.read()

import re
text = text.replace('dict(request=request,  (', '(')
text = text.replace('dict(request=request,  "', '"')
text = text.replace('dict(request=request,  [', '[')
text = text.replace('dict(request=request,  ', '') # catch all

with open('fastapi_app.py', 'w', encoding='utf-8') as f:
    f.write(text)
print('Fixed dicts.')
