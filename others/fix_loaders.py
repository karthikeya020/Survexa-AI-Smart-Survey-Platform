import os
import re

templates_dir = r"c:\Users\Krishna Karthikeya\OneDrive\Desktop\smart_survey_ai\templates"

for filename in os.listdir(templates_dir):
    if filename.endswith('.html') and filename != 'intro.html':
        filepath = os.path.join(templates_dir, filename)
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()

        # Remove loader div
        content = re.sub(r'<div id="loader">\s*<div class="spinner"></div>\s*</div>', '', content, flags=re.DOTALL)
        
        # Remove old script blocks that contain loader logic
        content = re.sub(r'<script>\s*// Loader Logic.+?</script>', '', content, flags=re.DOTALL)
        content = re.sub(r'<script>\s*window\.addEventListener\([\'"]load[\'"], function\(\) {.*?loader\.style.*?\}\);\s*</script>', '', content, flags=re.DOTALL)
        # some blocks are like `<script>... trigger loader on form submit ... loader.style.visibility ...</script>`
        content = re.sub(r'<script>.*?loader\.style.*?loader.*?getElementById.*?<\/script>', '', content, flags=re.DOTALL)

        # Remove any empty script tags that might be left
        content = re.sub(r'<script>\s*</script>', '', content, flags=re.DOTALL)

        # Inject unified script
        if 'script.js' not in content:
            script_tag = '    <script src="{{ url_for(\'static\', filename=\'js/script.js\') }}"></script>'
            content = content.replace('</body>', f'{script_tag}\n</body>')
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
print("Loaders fixed.")
