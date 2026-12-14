"""Probe run by Django's shell in the selected project environment: render views, run server calls, validate forms."""

import json

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client

MAX_HTML = 8000
MAX_PROGRESS = 20  # progress values returned: the first and last half of this, the rest only counted


def _client(username):
    if "testserver" not in settings.ALLOWED_HOSTS and "*" not in settings.ALLOWED_HOSTS:
        settings.ALLOWED_HOSTS = [*settings.ALLOWED_HOSTS, "testserver"]
    client = Client()
    if username:
        user = get_user_model().objects.filter(**{get_user_model().USERNAME_FIELD: username}).first()
        if user is None:
            return None, f"No user {username!r}."
        client.force_login(user)
    return client, None


def _decode(response):
    text = response.content.decode(errors="replace")
    try:
        return json.loads(text), text
    except ValueError:
        return None, text


def _render(url, username, args):
    client, problem = _client(username)
    if problem:
        return {"problem": problem}
    response = client.get(url, {"_method": "content", **args})
    data, text = _decode(response)
    html = data.get("html") if isinstance(data, dict) and "html" in data else text
    return {
        "status": response.status_code,
        "html": html[:MAX_HTML],
        "truncated": len(html) > MAX_HTML,
        "redirect": response.get("Location"),
    }


def _server_call(url, username, method, args):
    client, problem = _client(username)
    if problem:
        return {"problem": problem}
    response = client.post(url, {"_method": "sdc_server_call", "_sdc_func_name": method, "data": json.dumps(args)})
    data, text = _decode(response)
    if isinstance(data, dict) and "_return_data" in data:
        result = {"status": response.status_code, "return_data": data["_return_data"]}
        progress = data.get("_sdc_progress")
        if progress:
            # The method's send_progress values, in order; a per-row progress must not flood the agent's context.
            if len(progress) > MAX_PROGRESS:
                half = MAX_PROGRESS // 2
                result["progress_omitted"] = len(progress) - MAX_PROGRESS
                progress = progress[:half] + progress[-half:]
            result["progress"] = progress
        return result
    return {"status": response.status_code, "response": text[:MAX_HTML]}


def _validate_form(model_name, form_name, data, pk, username):
    from sdc_core.sdc_extentions.models import all_models, make_form, resolve_form

    models = all_models()
    model = models.get(model_name) or next(
        (cls for name, cls in models.items() if name.lower() == model_name.lower()), None)
    if model is None:
        return {"problem": f"No SdcModel {model_name!r}. Known models: {', '.join(sorted(models))}."}
    try:
        form_class = resolve_form(getattr(model.SdcMeta, form_name, None))
    except NotImplementedError:
        return {"problem": f"{model.__name__}.SdcMeta.{form_name} is not set."}
    user = None
    if username:
        user = get_user_model().objects.filter(**{get_user_model().USERNAME_FIELD: username}).first()
        if user is None:
            return {"problem": f"No user {username!r}."}
    kwargs = {"data": data}
    if pk is not None:
        instance = model.objects.filter(pk=pk).first()
        if instance is None:
            return {"problem": f"No {model.__name__} with pk {pk!r}."}
        kwargs["instance"] = instance
    form = make_form(form_class, user, **kwargs)
    valid = form.is_valid()
    return {
        "form": f"{form_class.__module__}.{form_class.__qualname__}",
        "valid": valid,
        "errors": {field: [str(e) for e in errors] for field, errors in form.errors.items()},
        "fields": list(form.fields),
    }


def _server_methods(url):
    from django.urls import resolve

    try:
        from sdc_core.sdc_extentions.views import is_valid_server_call
    except ImportError:
        def is_valid_server_call(name):
            return not name.startswith("_")
    try:
        view_class = getattr(resolve(url.split("?", 1)[0]).func, "view_class", None)
    except Exception:  # noqa: BLE001 - an unresolvable URL has no methods to list
        return []
    if view_class is None:
        return []
    skip = {"get_content", "get", "post", "put", "patch", "delete", "head"}
    return sorted(name for name, value in vars(view_class).items()
                  if callable(value) and name not in skip and is_valid_server_call(name))


def _render_many(items, username):
    results = []
    for item in items:
        try:
            rendered = _render(item["url"], username, {})
        except Exception as exc:  # noqa: BLE001 - the error of the project code is the result
            rendered = {"error": f"{type(exc).__name__}: {exc}"}
        if "html" in rendered:
            html = rendered.pop("html")
            rendered["html_excerpt"] = html[:600]
            rendered["truncated"] = len(html) > 600
        results.append({"tag": item["tag"], **rendered, "server_methods": _server_methods(item["url"])})
    return {"controllers": results}


def report(operation, payload):
    payload = json.loads(payload)
    try:
        if operation == "render_many":
            data = _render_many(payload["items"], payload["user"])
        elif operation == "render":
            data = _render(payload["url"], payload["user"], payload["args"])
        elif operation == "server_call":
            data = _server_call(payload["url"], payload["user"], payload["method"], payload["args"])
        else:
            data = _validate_form(payload["model"], payload["form"], payload["data"], payload["pk"], payload["user"])
    except Exception as exc:  # noqa: BLE001 - the error of the project code is the result
        data = {"error": f"{type(exc).__name__}: {exc}"}
    print(json.dumps({"behaviour": data}, default=str))
