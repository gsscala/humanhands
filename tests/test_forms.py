"""Filling in forms in a real browser. Skipped where Playwright has none installed."""

import asyncio
import random

import pytest
from test_browser import launch, person

import typescript
from humanhands import AsyncHuman, Human
from humanhands.dropdowns import route
from humanhands.fields import _keys

COUNTRIES = [
    *("Aachen", "Belgium", "Brazil", "Namibia", "Nauru", "New Caledonia"),
    *("New Zealand", "Nicaragua", "Niger", "Nigeria", "Norway", "Zoë", "Zürich"),
]
FORM = """
<body style="height: 3000px">
<input id="old" value="old"> <textarea id="lines">a\nb</textarea>
<div id="rich" contenteditable>old <b>text</b></div>
<select id="country"><option value="" disabled selected>Choose</option>
  <optgroup label="Nowhere" disabled><option>Narnia</option></optgroup>
  <option hidden>Nauru</option>VALUES</select>
<select id="box" size="4">LABELS</select>
<div id="custom" role="combobox" aria-expanded="false" aria-controls=":list:"
  style="width: 200px; margin-top: 900px; border: 1px solid">Pick</div>
<div id=":list:" role="listbox" hidden
  style="width: 200px; height: 90px; overflow: auto; border: 1px solid">ITEMS
  <div role="option" aria-disabled="true">Never</div></div>
<div role="listbox"><div role="option">Norway</div></div>
<input id="file" type="file" multiple hidden>
<button id="attach" onclick="file.click()">Attach</button> <button id="no">No</button>
<script>
  window.log = [];
  const note = (e) => log.push([e.type, e.target.id, e.target.value, e.isTrusted]);
  for (const type of ["change", "keydown"]) addEventListener(type, note, true);
  const list = document.getElementById(":list:");
  custom.onclick = () => {
    list.hidden = !list.hidden; custom.setAttribute("aria-expanded", !list.hidden); };
  list.onclick = (e) => { custom.textContent = e.target.textContent; custom.onclick(); };
</script>
"""
for word, option in (
    ("VALUES", "<option value='{}'>{}</option>"),
    ("LABELS", "<option title='{}'>{}</option>"),
    ("ITEMS", "<div role='option' title='{}'>{}</div>"),
):
    items = (option.format(i, name) for i, name in enumerate(COUNTRIES))
    FORM = FORM.replace(word, "".join(items))


@pytest.fixture
def form(page):
    page.set_content(FORM)
    return page


def human(page, **options):
    return Human(page, person(), rng=random.Random(3), **{"speed": 4, **options})


def changes(page):
    return [entry for entry in page.evaluate("log") if entry[0] == "change"]


def chosen(page, selector="#country"):
    return page.locator(selector).evaluate("e => e.selectedOptions[0].label")


@pytest.mark.parametrize("text", ["new", "", "Ünique"])
def test_fill_replaces_the_old_text(form, text):
    me = human(form)
    for name in ("#old", "#lines"):
        me.fill(form.locator(name), text, typos=2)
        assert form.locator(name).input_value() == text
    me.fill(form.locator("#rich"), text)
    assert form.locator("#rich").inner_text().strip() == text


def test_fill_selects_nothing_in_an_empty_field(form):
    form.evaluate("old.value = ''")
    human(form).fill(form.locator("#old"), "new")
    assert form.locator("#old").input_value() == "new"
    keys = form.evaluate("log.filter(entry => entry[0] === 'keydown').length")
    assert keys == 3


def test_select_uses_the_keyboard(form):
    me = human(form, speed=2)
    names = ["Niger", "Nigeria", "New Zealand", "Aachen", "Zürich", "Belgium"]
    for number, name in enumerate(names, 1):
        me.select(form.locator("#country"), name)
        assert chosen(form) == name
        assert len(changes(form)) == number
    assert all(trusted for *_, trusted in changes(form)) or form.evaluate(
        "navigator.platform.startsWith('Mac')"
    )
    me.select(form.locator("#country"), "Belgium")  # It already is.
    assert len(changes(form)) == len(names)


def test_select_goes_by_value_too(form):
    human(form).select(form.locator("#country").element_handle(), "7")
    assert chosen(form) == COUNTRIES[7]


def test_select_falls_back_if_keys_do_nothing(form):
    form.evaluate("addEventListener('keydown', e => e.preventDefault(), true)")
    form.evaluate("country.addEventListener('mousedown', e => e.preventDefault())")
    human(form).select(form.locator("#country"), "Norway")
    assert chosen(form) == "Norway"


def test_select_is_not_repeated_when_the_page_resets_it(form):
    form.evaluate("country.addEventListener('change', () => country.selectedIndex = 0)")
    human(form).select(form.locator("#country"), "Norway")
    assert len(changes(form)) == 1


def test_select_may_lead_to_another_page(form):
    form.evaluate(
        "country.addEventListener('change', () => { location = 'about:blank' })"
    )
    human(form).select(form.locator("#country"), "Norway")
    form.wait_for_url("about:blank")


@pytest.mark.parametrize("name", ["Belgium", "Norway"])
def test_select_scrolls_lists_that_stay_open(form, name):
    human(form).select(form.locator("#box"), name)
    assert chosen(form, "#box") == name


def test_select_works_in_dropdowns_made_by_the_page(form):
    me = human(form)
    for name in ("Norway", "Aachen"):
        me.select(form.locator("#custom"), name)
        assert form.locator("#custom").inner_text() == name
    form.locator("#custom").evaluate("e => e.click()")  # Open already.
    me.select(form.locator("#custom"), "Niger")
    assert form.locator("#custom").inner_text() == "Niger"
    with pytest.raises(ValueError, match="disabled"):
        me.select(form.locator("#custom"), "Never")


def test_select_does_not_miss_options_at_the_edge_of_the_list(form):
    me = human(form, speed=20)
    for name in ["Norway", "Nauru", "Nigeria", "Belgium", "Zoë", "Namibia"] * 2:
        me.select(form.locator("#custom"), name)
        assert form.locator("#custom").inner_text() == name


def test_select_reports_what_cannot_be_chosen(form, monkeypatch):
    monkeypatch.setattr("humanhands.dropdowns._OPENS_WITHIN", 0.2)
    me = human(form)
    for name, option, message in (
        ("#country", "Atlantis", "no option"),
        ("#country", "Narnia", "disabled"),
        ("#custom", "Atlantis", "no option"),
    ):
        with pytest.raises(ValueError, match=message):
            me.select(form.locator(name), option)
    assert not changes(form)


def test_upload(form, tmp_path, monkeypatch):
    paths = [tmp_path / "cv.pdf", tmp_path / "letter.txt"]
    for path in paths:
        path.write_text("x")
    me = human(form)
    me.upload(form.locator("#attach"), *paths)
    names = form.locator("#file").evaluate("e => [...e.files].map(f => f.name)")
    assert names == ["cv.pdf", "letter.txt"]
    with pytest.raises(FileNotFoundError):
        me.upload(form.locator("#attach"), tmp_path / "missing")
    monkeypatch.setattr("humanhands.uploads._OPENS_WITHIN", 0.2)
    with pytest.raises(ValueError, match="did not open"):
        me.upload(form.locator("#no"), paths[0])


def test_everything_works_with_asyncio_and_in_frames(tmp_path):
    pytest.importorskip("playwright")
    from playwright.async_api import async_playwright

    path = tmp_path / "cv.pdf"
    path.write_text("x")

    async def main():
        async with async_playwright() as p:
            browser = await launch(p.chromium.launch)
            context = await browser.new_context(no_viewport=True)
            page = await context.new_page()
            await page.set_content(
                "<body style='margin: 0'><p style='height: 1500px'>Above</p>"
                "<iframe style='width: 700px; height: 3100px'></iframe>"
            )
            frame = page.frames[1]
            await frame.set_content(FORM)
            me = AsyncHuman(page, person(), speed=4, show_cursor=True)
            await me.fill(frame.locator("#old"), "new")
            await me.select(frame.locator("#country"), "Niger")
            await me.select(frame.locator("#custom"), "Norway")
            await me.upload(frame.locator("#attach"), path)
            assert await frame.locator("#old").input_value() == "new"
            assert await frame.locator("#country").input_value() == "8"
            assert await frame.locator("#custom").inner_text() == "Norway"
            assert await frame.locator("#file").evaluate("e => e.files.length") == 1
            await browser.close()

    asyncio.run(main())


def test_forms_need_a_page():
    with pytest.raises(TypeError, match="Playwright page"):
        Human(NotAPage()).select("x", "y")
    with pytest.raises(TypeError, match="Playwright page"):
        Human(NotAPage(), show_cursor=True)


class NotAPage:
    def button_down(self, button, count): ...


@pytest.mark.parametrize(
    ("current", "target", "keys"),
    [
        (0, 1, ("", 1)),
        (3, 0, ("a", 0)),
        (0, 6, ("ne", 1)),
        (12, 11, ("", -1)),
        (0, 12, ("z", 1)),
    ],
)
def test_finds_a_short_way_to_an_option(current, target, keys):
    assert route(COUNTRIES, [True] * len(COUNTRIES), current, target) == keys


def test_disabled_options_are_passed_over():
    assert route(["a", "b", "c", "d"], [False, True, False, True], 0, 3) == ("d", 0)
    assert route(["x1", "x2", "x3"], [False, False, True], 0, 2) == ("", 1)


DATES = """
<body style="margin: 40px"><input id="date" type="date" value="2020-12-31">
<input id="wide" type="date" style="width: 500px"> <input id="time" type="time">
<input id="month" type="month"> <input id="both" type="datetime-local">
<script>
  window.typed = 0;
  addEventListener("keydown", (e) => { typed += /[0-9]/.test(e.key); });
</script>"""


@pytest.mark.parametrize("locale", ["en-US", "de-DE"])
def test_fill_takes_dates_and_times(page, locale):
    page = page.context.browser.new_page(locale=locale)
    page.set_content(DATES)
    me = human(page)
    for name, text in (
        ("#date", "1991-03-09"),
        ("#wide", "2024-11-25"),
        ("#time", "18:05"),
        ("#month", "2024-02"),
        ("#both", "2024-02-03T07:30"),
        ("#date", ""),
    ):
        me.fill(page.locator(name), text)
        assert page.locator(name).input_value() == text
    assert page.evaluate("typed") == 8 + 8 + 4


def test_dates_are_typed_in_the_order_of_the_language():
    date = {"type": "date", "order": ["day", "literal", "month", "literal", "year"]}
    assert _keys("1991-03-09", date) == "09031991"
    time = {"type": "time", "order": ["hour", "literal", "minute", "dayPeriod"]}
    for text, keys in (("18:05", "0605p"), ("00:30", "1230a"), ("12:00", "1200p")):
        assert _keys(text, time) == keys


@pytest.mark.skipif(typescript.in_use, reason="replaces the keyboard of a page")
def test_fill_notices_that_keys_are_lost(page):
    page.set_content("<input id=field>")
    me = human(page)
    lost = []
    down = page.keyboard.down

    def lose(key):
        lost.append(key)
        if len(lost) > 3:
            down(key)

    page.keyboard.down = lose
    me.fill(page.locator("#field"), "abc")
    assert page.locator("#field").input_value() == "abc"
    page.keyboard.down = lost.append
    with pytest.raises(ValueError, match="got nothing"):
        me.fill(page.locator("#field"), "abc")
