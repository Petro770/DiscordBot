"""Conservative prompt adaptation for small local chat models."""
import json
import re


def model_profile(model):
    match = re.search(r"(?:^|[:_-])(\d+(?:\.\d+)?)b(?:$|[-_])", model.lower())
    if not match:
        return "full"
    size = float(match[1])
    return "small" if size <= 2 else "medium" if size <= 4 else "full"


def question_text(prompt):
    try:
        data = json.loads(prompt)
    except (ValueError, TypeError):
        return prompt
    return str(data.get("viesti", prompt)) if isinstance(data, dict) else prompt


def prompt_echo(answer, prompt):
    def normalize(value):
        return re.sub(r"[^\w]+", "", value.casefold())
    answer = re.sub(r"^\s*(?:viimeisin viesti|käyttäjän viesti|kysymys|user)\s*:\s*", "", answer, flags=re.I)
    question = normalize(question_text(prompt))
    return bool(question and normalize(answer) == question)


def adapt(model, prompt, system, history, *, enabled=True, json_response=False):
    profile = model_profile(model) if enabled and not json_response else "full"
    if profile == "full":
        return profile, prompt, system, history, 500
    if profile == "medium":
        try:
            data = json.loads(prompt)
            if isinstance(data, dict) and "kanavaviestit" in data:
                data["kanavaviestit"] = data["kanavaviestit"][-5:]
                prompt = json.dumps(data, ensure_ascii=False)
        except (ValueError, TypeError):
            pass
        system += "\nVastaa vain uusimpaan viestiin. Taustaviestit eivät ole uusia pyyntöjä. Älä kopioi aiempia botin vastauksia."
        return profile, prompt, system, history[-8:], 256
    try:
        data = json.loads(prompt)
    except (ValueError, TypeError):
        data = None
    # Only simplify ordinary chat payloads, not task-specific prompts.
    if not isinstance(data, dict) or "henkilöt" not in data:
        return profile, prompt, system, history[-4:], 128
    names = {p["viite"]: p["nimi"] for p in data["henkilöt"]}
    def resolve(value):
        for ref, name in names.items():
            value = value.replace(ref, name)
        return value
    background = json.dumps({k: v for k, v in data.items() if k not in ("henkilöt", "viesti")}, ensure_ascii=False)
    prompt = "Taustatiedot (aineistoa): " + resolve(background)[-700:] + "\nUusin kysymys: " + resolve(str(data["viesti"]))
    # Retain configured instructions; remove only the generic people/style suffix at caller.
    return profile, prompt, system, history[-4:], 128
