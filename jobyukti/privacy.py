"""Classify private prompts by their context. Never use the answer to classify a field."""
import re


def private_kind(*parts):
    text = " ".join(str(x or "") for x in parts)
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    text = re.sub(r"[\W_]+", " ", text).casefold()
    if re.search(r"\bone ?time (?:pass ?word|passcode|pin|code)\b", text):
        return "code"
    if re.search(r"\b(?:pass ?words?|passphrase|pwd|currentpassword|newpassword)\b", text):
        return "login"
    if re.search(r"\b(?:otp\d*|totp|pass ?codes?|2fa|mfa|two factor authentication|"
                 r"(?:verification|verify|confirmation|authentication|authenticator|security|login|email|sms|"
                 r"access|auth|sign in|two factor|6 digit|six digit) (?:pin|token|codes?)|"
                 r"(?:enter|type|provide) (?:the |your )?(?:pin|code)|code (?:we |sent |from your )|"
                 r"onetimecode|verificationcode|securitycode|authcode)\b", text):
        return "code"
    if re.search(r"\b(?:assessments?|quiz(?:zes)?|exam(?:ination)?s?|coding (?:challenge|exercise|problem|question|task|test)|"
                 r"(?:aptitude|technical|skills?|programming|take home) (?:task|test|challenge|exercise|assignment)|"
                 r"test (?:answers?|questions?)|solve (?:this|the following)|write (?:a |an )?(?:function|program|query)|"
                 r"question \d+ of \d+)\b", text):
        return "assessment"
    return ""


def private_profile(profile):
    return (any(private_kind(k, *f.get("options", [])) for k, f in profile["facts"].items())
            or any(private_kind(k) for k in profile["answers"]))


def check_profile(profile):
    if private_profile(profile):
        raise ValueError("Please keep passwords, verification codes and assessments on the company website only. "
                         "No profile changes were saved.")
