"""Fixed wording for salary questions and answers, in the three languages."""

from decimal import Decimal

from kaghaz.rag.facts import Choice, Fact, FactNeeded, SalaryFacts
from kaghaz.rag.language import Language

Texts = dict[Language, str]

_ASK: dict[Fact, Texts] = {
    Fact.SALARY_AMOUNT: {
        "en": "What is your whole salary, with all allowances, in rupees per month?",
        "roman_ur": "Tamam allowances mila kar aap ki poori tankhwah mahine ki kitne rupay hai?",
        "ur": "تمام الاؤنس ملا کر آپ کی پوری تنخواہ ماہانہ کتنے روپے ہے؟",
    },
    Fact.SALARY_PERIOD: {
        "en": "Is Rs. {salary} your salary for a month or for a year?",
        "roman_ur": "Rs. {salary} aap ki mahine ki tankhwah hai ya saal ki?",
        "ur": "{salary} روپے آپ کی ماہانہ تنخواہ ہے یا سالانہ؟",
    },
    Fact.MEDICAL_ALLOWANCE: {
        "en": "Does this salary include a medical allowance?",
        "roman_ur": "Kya is tankhwah mein medical allowance shamil hai?",
        "ur": "کیا اس تنخواہ میں میڈیکل الاؤنس شامل ہے؟",
    },
    Fact.MEDICAL_COVER: {
        "en": "Does your employer also give you free medical treatment or repay your medical bills?",
        "roman_ur": "Kya aap ki company muft ilaaj bhi deti hai ya ilaaj ke bill wapas karti hai?",
        "ur": "کیا آپ کا ادارہ مفت علاج بھی دیتا ہے یا علاج کے بل واپس کرتا ہے؟",
    },
    Fact.MEDICAL_AMOUNT: {
        "en": "How much is the medical allowance, in rupees per {period}?",
        "roman_ur": "Medical allowance {period} kitne rupay hai?",
        "ur": "میڈیکل الاؤنس {period} کتنے روپے ہے؟",
    },
    Fact.BASIC_SALARY: {
        "en": "What is your basic salary, without any allowances, in rupees per {period}?",
        "roman_ur": "Allowances ke baghair aap ki basic salary {period} kitne rupay hai?",
        "ur": "الاؤنس کے بغیر آپ کی بنیادی تنخواہ {period} کتنے روپے ہے؟",
    },
}
_WHY: dict[Fact, Texts] = {
    Fact.SALARY_AMOUNT: {
        "en": "The rate depends on how much you earn in the year.",
        "roman_ur": "Tax ki sharah saal ki kamai par hoti hai.",
        "ur": "ٹیکس کی شرح سال بھر کی آمدنی پر ہوتی ہے۔",
    },
    Fact.MEDICAL_COVER: {
        "en": "A medical allowance can be partly free of tax, but only if the employer does not "
        "also pay for treatment.",
        "roman_ur": "Medical allowance ka kuch hissa tax se azaad ho sakta hai, lekin sirf tab jab "
        "company ilaaj ka kharcha na deti ho.",
        "ur": "میڈیکل الاؤنس کا کچھ حصہ ٹیکس سے مستثنیٰ ہو سکتا ہے، مگر صرف تب جب ادارہ علاج کا خرچ نہ دیتا ہو۔",
    },
    Fact.BASIC_SALARY: {
        "en": "The tax-free part is limited to 10% of basic salary.",
        "roman_ur": "Tax se azaad hissa basic salary ke 10% tak hai.",
        "ur": "مستثنیٰ حصہ بنیادی تنخواہ کے 10% تک ہے۔",
    },
}
_WHY[Fact.SALARY_PERIOD] = _WHY[Fact.SALARY_AMOUNT]
_WHY[Fact.MEDICAL_ALLOWANCE] = {
    "en": "Part of a medical allowance can be free of tax.",
    "roman_ur": "Medical allowance ka kuch hissa tax se azaad ho sakta hai.",
    "ur": "میڈیکل الاؤنس کا کچھ حصہ ٹیکس سے مستثنیٰ ہو سکتا ہے۔",
}
_WHY[Fact.MEDICAL_AMOUNT] = _WHY[Fact.MEDICAL_ALLOWANCE]
_YES_NO: dict[Language, tuple[str, str]] = {
    "en": ("Yes", "No"),
    "roman_ur": ("Haan", "Nahi"),
    "ur": ("جی ہاں", "نہیں"),
}
_PERIODS: dict[Language, tuple[str, str]] = {
    "en": ("month", "year"),
    "roman_ur": ("mahana", "saalana"),
    "ur": ("ماہانہ", "سالانہ"),
}

_ANSWER: dict[str, Texts] = {
    "tax": {
        "en": "The income tax on a salary of Rs. {salary} a year is Rs. {tax} for tax year "
        "{year}, about Rs. {monthly} a month.",
        "roman_ur": "Tax year {year} mein Rs. {salary} saalana tankhwah par income tax Rs. {tax} "
        "hai, yaani taqreeban Rs. {monthly} mahana.",
        "ur": "ٹیکس سال {year} میں {salary} روپے سالانہ تنخواہ پر انکم ٹیکس {tax} روپے ہے، یعنی تقریباً {monthly} روپے ماہانہ۔",
    },
    "no_tax": {
        "en": "There is no income tax on a salary of Rs. {salary} a year for tax year {year}: "
        "the taxable income is not above Rs. {limit}.",
        "roman_ur": "Tax year {year} mein Rs. {salary} saalana tankhwah par koi income tax nahi: "
        "taxable income Rs. {limit} se zyada nahi hai.",
        "ur": "ٹیکس سال {year} میں {salary} روپے سالانہ تنخواہ پر کوئی انکم ٹیکس نہیں: قابلِ ٹیکس آمدنی {limit} روپے سے زیادہ نہیں۔",
    },
    "working": {
        "en": "Your slab is taxable income above Rs. {over}: Rs. {fixed} plus {percent}% of the part "
        "of Rs. {taxable} that is above it.",
        "roman_ur": "Aap ka slab Rs. {over} se zyada taxable income wala hai: Rs. {fixed} jama "
        "Rs. {taxable} ke us hissay ka {percent}% jo is se upar hai.",
        "ur": "آپ کا سلیب {over} روپے سے زیادہ قابلِ ٹیکس آمدنی والا ہے: {fixed} روپے جمع {taxable} روپے کے اُس حصے کا {percent}% جو اس سے اوپر ہے۔",
    },
    "exempt": {
        "en": "Rs. {exempt} a year of your medical allowance is free of tax, because your "
        "employer does not provide or repay treatment. The limit is 10% of basic salary.",
        "roman_ur": "Aap ke medical allowance mein se saalana Rs. {exempt} par tax nahi, kyun ke "
        "company ilaaj ka kharcha nahi deti. Had basic salary ka 10% hai.",
        "ur": "آپ کے میڈیکل الاؤنس میں سے سالانہ {exempt} روپے پر ٹیکس نہیں، کیونکہ ادارہ علاج کا خرچ نہیں دیتا۔ حد بنیادی تنخواہ کا 10% ہے۔",
    },
    "exempt_effect": {
        "en": "This fact changed the answer: if your employer paid for treatment, the whole "
        "allowance would be taxed and the tax would be Rs. {other}.",
        "roman_ur": "Is baat se jawab badla: agar company ilaaj ka kharcha deti to poore "
        "allowance par tax hota aur tax Rs. {other} banta.",
        "ur": "اس بات سے جواب بدلا: اگر ادارہ علاج کا خرچ دیتا تو پورے الاؤنس پر ٹیکس ہوتا اور ٹیکس {other} روپے بنتا۔",
    },
    "allowance_taxed": {
        "en": "Your whole medical allowance is taxed, because your employer also provides or "
        "repays treatment.",
        "roman_ur": "Aap ke poore medical allowance par tax hai, kyun ke company ilaaj ka kharcha "
        "bhi deti hai.",
        "ur": "آپ کے پورے میڈیکل الاؤنس پر ٹیکس ہے، کیونکہ ادارہ علاج کا خرچ بھی دیتا ہے۔",
    },
    "taxed_effect": {
        "en": "This fact changed the answer: without that cover, an allowance of up to 10% of "
        "basic salary would be free of tax.",
        "roman_ur": "Is baat se jawab badla: agar yeh sahulat na hoti to basic salary ke 10% tak "
        "allowance par tax na hota.",
        "ur": "اس بات سے جواب بدلا: اگر یہ سہولت نہ ہوتی تو بنیادی تنخواہ کے 10% تک الاؤنس پر ٹیکس نہ ہوتا۔",
    },
    "allowance_exempt": {
        "en": "Your medical allowance is free of tax up to 10% of your basic salary, because your "
        "employer does not provide or repay treatment. Anything above that is taxed.",
        "roman_ur": "Aap ke medical allowance par basic salary ke 10% tak tax nahi, kyun ke "
        "company ilaaj ka kharcha nahi deti. Is se upar ke hissay par tax hai.",
        "ur": "آپ کے میڈیکل الاؤنس پر بنیادی تنخواہ کے 10% تک ٹیکس نہیں، کیونکہ ادارہ علاج کا خرچ نہیں دیتا۔ اس سے اوپر کے حصے پر ٹیکس ہے۔",
    },
    "cover_effect": {
        "en": "This fact changed the answer: if your employer paid for treatment, the whole "
        "allowance would be taxed.",
        "roman_ur": "Is baat se jawab badla: agar company ilaaj ka kharcha deti to poore "
        "allowance par tax hota.",
        "ur": "اس بات سے جواب بدلا: اگر ادارہ علاج کا خرچ دیتا تو پورے الاؤنس پر ٹیکس ہوتا۔",
    },
    "cover_exempt": {
        "en": "There is no income tax on medical treatment your employer gives you, or on medical "
        "bills it repays, if this is part of your terms of employment.",
        "roman_ur": "Company jo ilaaj karwati hai ya ilaaj ke jo bill wapas karti hai, us par "
        "income tax nahi, agar yeh aap ki mulazmat ki sharait mein shamil ho.",
        "ur": "ادارہ جو علاج کرواتا ہے یا علاج کے جو بل واپس کرتا ہے، اُس پر انکم ٹیکس نہیں، اگر یہ آپ کی ملازمت کی شرائط میں شامل ہو۔",
    },
    "cover_exempt_amount": {
        "en": "There is no income tax on the Rs. {amount} of medical treatment or bills your "
        "employer pays, if this is part of your terms of employment.",
        "roman_ur": "Company ilaaj ya ilaaj ke bill ke jo Rs. {amount} deti hai, un par income tax "
        "nahi, agar yeh aap ki mulazmat ki sharait mein shamil ho.",
        "ur": "ادارہ علاج یا علاج کے بل کے جو {amount} روپے دیتا ہے، اُن پر انکم ٹیکس نہیں، اگر یہ آپ کی ملازمت کی شرائط میں شامل ہو۔",
    },
    "cover_conditions": {
        "en": "The National Tax Number of the hospital or clinic must be given, and your employer "
        "must certify and attest the bills.",
        "roman_ur": "Hospital ya clinic ka National Tax Number dena zaroori hai, aur company ko "
        "bill ki tasdeeq karni hoti hai.",
        "ur": "ہسپتال یا کلینک کا نیشنل ٹیکس نمبر دینا ضروری ہے، اور ادارے کو بلوں کی تصدیق کرنی ہوتی ہے۔",
    },
    "cover_limits": {
        "en": "This rule is about treatment and bills. It does not name insurance premiums, and "
        "it does not cover a fixed allowance paid in cash.",
        "roman_ur": "Yeh rule ilaaj aur bill ke baare mein hai. Is mein insurance premium ka zikr "
        "nahi, aur cash mein milne wala muqarrar allowance is mein nahi aata.",
        "ur": "یہ اصول علاج اور بلوں کے بارے میں ہے۔ اس میں انشورنس پریمیم کا ذکر نہیں، اور نقد ملنے والا مقررہ الاؤنس اس میں نہیں آتا۔",
    },
    "allowance_limit": {
        "en": "A medical allowance is free of tax up to 10% of basic salary, but only if the "
        "employer does not provide or repay treatment.",
        "roman_ur": "Medical allowance basic salary ke 10% tak tax free hai, lekin sirf tab jab "
        "company ilaaj ka kharcha na deti ho.",
        "ur": "میڈیکل الاؤنس بنیادی تنخواہ کے 10% تک ٹیکس سے مستثنیٰ ہے، مگر صرف تب جب ادارہ علاج کا خرچ نہ دیتا ہو۔",
    },
    "limit_of_basic": {
        "en": "On a basic salary of Rs. {basic}, the limit is Rs. {limit} for the same period.",
        "roman_ur": "Rs. {basic} basic salary par yeh had usi muddat ke liye Rs. {limit} hai.",
        "ur": "{basic} روپے بنیادی تنخواہ پر یہ حد اسی مدت کے لیے {limit} روپے ہے۔",
    },
    "limit_if_basic": {
        "en": "If the whole Rs. {basic} is basic salary, the limit is Rs. {limit} for the same "
        "period. If part of it is allowances, the limit is lower.",
        "roman_ur": "Agar poore Rs. {basic} basic salary hain to had usi muddat ke liye "
        "Rs. {limit} hai. Agar is mein allowances bhi hain to had kam hogi.",
        "ur": "اگر پورے {basic} روپے بنیادی تنخواہ ہیں تو حد اسی مدت کے لیے {limit} روپے ہے۔ اگر اس میں الاؤنس بھی شامل ہیں تو حد کم ہوگی۔",
    },
    "assumes": {
        "en": "These rates apply when salary is more than 75% of your taxable income. Other "
        "income, other tax-free allowances and tax credits are not counted here.",
        "roman_ur": "Yeh sharah tab lagti hai jab tankhwah aap ki taxable income ke 75% se zyada "
        "ho. Doosri kamai, doosre tax free allowances aur tax credits yahan shamil nahi.",
        "ur": "یہ شرح تب لگتی ہے جب تنخواہ آپ کی قابلِ ٹیکس آمدنی کے 75% سے زیادہ ہو۔ دوسری آمدنی، دیگر مستثنیٰ الاؤنس اور ٹیکس کریڈٹ یہاں شامل نہیں۔",
    },
}


def rupees(amount: Decimal) -> str:
    """An amount with thousands separators, and paisa only if there are any."""
    return f"{amount:,.2f}".removesuffix(".00")


def say(name: str, language: Language, **amounts: Decimal | str) -> str:
    """One sentence of an answer."""
    shown = {k: rupees(v) if isinstance(v, Decimal) else v for k, v in amounts.items()}
    return _ANSWER[name][language].format(**shown)


def ask_for(fact: Fact, facts: SalaryFacts, language: Language) -> FactNeeded:
    """The question for one missing fact, with its reason and buttons."""
    month, year = _PERIODS[language]
    yes, no = _YES_NO[language]
    choices: list[Choice] = []
    if fact in {Fact.MEDICAL_ALLOWANCE, Fact.MEDICAL_COVER}:
        choices = [Choice(label=yes, value=True), Choice(label=no, value=False)]
    elif fact is Fact.SALARY_PERIOD:
        choices = [
            Choice(label=month.capitalize(), value="month"),
            Choice(label=year.capitalize(), value="year"),
        ]
    if fact is Fact.SALARY_AMOUNT:  # asked for per month, whatever else was said
        facts = facts.model_copy(update={"salary_period": "month"})
    return FactNeeded(
        fact=fact,
        question=_ASK[fact][language].format(
            salary=rupees(facts.salary_amount or Decimal(0)),
            period=year if facts.salary_period == "year" else month,
        ),
        why=_WHY[fact][language],
        choices=choices,
        facts=facts,
    )
