import re

with open("app.py", "r", encoding="utf-8") as f:
    code = f.read()

# 1. Imports
code = re.sub(
    r"from flask import Flask, render_template, request, redirect, session, flash, Response, jsonify\n",
    "from fastapi import FastAPI, Request, Response, Form, Depends\n"
    "from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse\n"
    "from fastapi.templating import Jinja2Templates\n"
    "from fastapi.staticfiles import StaticFiles\n"
    "from starlette.middleware.sessions import SessionMiddleware\n",
    code
)

# 2. App Initialization
code = re.sub(
    r"app = Flask\(__name__\)\napp\.secret_key = \"survexa_super_secret_key_2026\"\n",
    "app = FastAPI()\n"
    "app.add_middleware(SessionMiddleware, secret_key=\"survexa_super_secret_key_2026\")\n"
    "app.mount(\"/static\", StaticFiles(directory=\"static\"), name=\"static\")\n"
    "templates = Jinja2Templates(directory=\"templates\")\n"
    "\n"
    "def flash(request: Request, message: str, category: str = \"message\"):\n"
    "    if \"flash_messages\" not in request.session:\n"
    "        request.session[\"flash_messages\"] = []\n"
    "    request.session[\"flash_messages\"].append({\"message\": message, \"category\": category})\n"
    "\n"
    "def get_flashed_messages(request: Request):\n"
    "    messages = request.session.pop(\"flash_messages\", [])\n"
    "    return [m[\"message\"] for m in messages]\n"
    "\n"
    "templates.env.globals['get_flashed_messages'] = get_flashed_messages\n\n",
    code
)

# 3. Route definitions
def repl_route(match):
    route_decorator = match.group(1)
    func_def = match.group(2)
    if "methods=" not in route_decorator:
        route_decorator = route_decorator.replace(")", ", methods=[\"GET\"])")
    route_decorator = route_decorator.replace("@app.route", "@app.api_route")

    if "(" in func_def and ")" in func_def:
        inside_parens = re.search(r"\((.*?)\)", func_def).group(1)
        if inside_parens.strip():
            new_func_def = func_def.replace("(", "(request: Request, ")
        else:
            new_func_def = func_def.replace("()", "(request: Request)")
    else:
        new_func_def = func_def

    new_func_def = new_func_def.replace("def ", "async def ")
    return f"{route_decorator}\n{new_func_def}"

code = re.sub(r"(@app\.route[^\n]+)\n(def [^\n]+:)", repl_route, code)

# 4. Form handling
code = code.replace("request.form", "(await request.form())")

# 5. Other request properties
code = code.replace("request.args.get", "request.query_params.get")
code = code.replace("request.files.get", "(await request.form()).get")

# 6. Session
code = code.replace("session[", "request.session[")
code = code.replace("session.get(", "request.session.get(")
code = code.replace("session.clear()", "request.session.clear()")
code = code.replace('not in session', 'not in request.session')
code = code.replace('in session', 'in request.session')

# 7. Flash
code = code.replace("flash(", "flash(request, ")

# 8. Render Template - FIXING THE REGEX HERE
# Match render_template(something) where something goes until the last parenthesis
def repl_render(match):
    template = match.group(1)
    kwargs = match.group(2)
    if kwargs.strip():
        kwargs = kwargs.strip()
        if kwargs.startswith(","): kwargs = kwargs[1:]
        return f'templates.TemplateResponse({template}, dict(request=request, {kwargs}))'
    else:
        return f'templates.TemplateResponse({template}, {{"request": request}})'

# Use \s* and match the closing parenthesis!
code = re.sub(r'render_template\(([^,)]+)(.*?)\)', repl_render, code)

# 9. Redirects
code = re.sub(r'redirect\((.*?)\)', r'RedirectResponse(url=\1, status_code=303)', code)

# 10. Jsonify
code = re.sub(r'jsonify\((.*?)\)', r'JSONResponse(content=\1)', code)

# 11. Response
code = code.replace('mimetype=', 'media_type=')

# Write back
with open("fastapi_app.py", "w", encoding="utf-8") as f:
    f.write(code)

print("Refactoring complete.")
