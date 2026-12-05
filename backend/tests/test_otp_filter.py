"""Every OTP example must be blocked; every normal message must pass.

Add any real-world OTP shape you see (anonymized) to OTP_MESSAGES — never remove one.
"""

import pytest

from app.security.otp_filter import OtpFilter, is_otp

OTP_MESSAGES = [
    # Hebrew — banks, cards, government, health funds
    "קוד האימות שלך הוא 483920",
    "קוד אימות: 1234. אין למסור את הקוד לאף אחד",
    "הסיסמה החד פעמית שלך היא 552190",
    "סיסמה חד פעמית לכניסה לאתר: 77812",
    "סיסמא חד-פעמית: 908172",
    "קוד חד פעמי לאישור העסקה: 4471",
    "קוד הכניסה לאפליקציה: 316 902",
    "קוד ההזדהות שלך 7781-2209",
    "לאימות זהותך הזן את הקוד 30491",
    "הקוד שלך הוא 8812",
    "קוד: 552211",
    "הקוד לאישור הוא 90 12 33",
    "ישראכרט: קוד לאישור התחברות 662190. אל תמסור את הקוד",
    "מכבי: קוד גישה לאתר 4412",
    "gov.il קוד סודי 120934",
    "קוד אימות‏ 4821",  # hidden RTL mark
    "קוד אִימוּת 9921",  # niqqud
    # English
    "Your verification code is 123456",
    "123456 is your Microsoft account security code",
    "G-482910 is your Google verification code.",
    "Your WhatsApp code: 482-910. Don't share this code with others",
    "Use 9182 as your one-time password",
    "Your OTP is 8812",
    "Login code: 55120",
    "Your Amazon passcode is 309182",
    "2FA code 778812",
    "Your PIN code 4412",
    "Enter code 77 12 90 to verify",
    "<#> Your code is 123456 FA+9qCX9VSu",
    "Confirmation code: 4591",
    "Use this authentication code to sign in: 662211",
]

NORMAL_MESSAGES = [
    'חיוב בכרטיס המסתיים ב-1234 בסך 250.00 ש"ח בשופרסל אושר',
    'תזכורת: תור לד"ר כהן ביום שלישי 12/03 בשעה 10:30',
    "מזל טוב! יום הולדת לדנה מחר",
    "החשבון החודשי של חברת החשמל בסך 412.50 ₪ ירד מחשבונך",
    'הרכב שלך מוזמן לטיפול 15,000 ק"מ ביום ראשון',
    "פוליסת הביטוח 4471 מתחדשת ב-01/02/2027",
    "Your package will arrive tomorrow between 10:00 and 14:00",
    "Meeting moved to Thursday 3pm, room 204",
    "Your bill of $45.20 is ready",
    "התקשר אלינו 03-1234567",
    "",
]


@pytest.mark.parametrize("msg", OTP_MESSAGES)
def test_otp_is_blocked(msg: str) -> None:
    assert is_otp(msg), f"OTP leaked through filter: {msg!r}"


@pytest.mark.parametrize("msg", NORMAL_MESSAGES)
def test_normal_message_passes(msg: str) -> None:
    assert not is_otp(msg), f"Normal message wrongly dropped: {msg!r}"


def test_subject_is_checked() -> None:
    assert is_otp("Please see below", subject="Your verification code")


def test_blocked_sender() -> None:
    f = OtpFilter.from_list(["Isracard-OTP", " "])
    assert f.is_otp("hello", sender="isracard-otp")
    assert not f.is_otp("hello", sender="friend")


def test_none_text() -> None:
    assert not is_otp(None)
