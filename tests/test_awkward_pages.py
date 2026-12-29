"""Pages with something awkward that real websites have. Each is tried with one person."""

import random

import pytest
from conftest import person

from humanhands import Human

CASES = {}


def case(name, html, act, check):
    CASES[name] = html, act, check


B = '<button id=b onclick="window.hit=(window.hit||0)+1">Target</button>'
hit = lambda p: p.evaluate("window.hit") == 1
clk = lambda s="#b": lambda h, p: h.click(p.locator(s))
val = lambda s, v: lambda p: p.locator(s).input_value() == v
SP = "<div style='height:{}px'></div>"
# Covered
case(
    "sticky header",
    f"<body style='margin:0'><div style='position:sticky;top:0;height:260px;background:#ccc'>Head</div>{SP.format(60)}{B}{SP.format(3000)}<script>scrollTo(0,150)</script>",
    clk(),
    hit,
)
case(
    "fixed footer over it",
    f"<body style='margin:0'><div style='position:fixed;bottom:0;height:150px;width:100%;background:#ccc'>Cookies</div>{SP.format(600)}{B}{SP.format(3000)}",
    clk(),
    hit,
)
case(
    "partly covered",
    "<body style='margin:0'><button id=b style='width:300px;height:60px' onclick='window.hit=1'>T</button><div style='position:fixed;left:0;top:0;width:200px;height:90px;background:#ccc'></div>",
    clk(),
    hit,
)


def covered(h, p):
    try:
        h.click(p.locator("#b"))
    except ValueError:
        p.evaluate("window.said=1")


case(
    "modal overlay is reported",
    f"{B}<div id=o style='position:fixed;inset:0;background:#0008'>Subscribe!</div>",
    covered,
    lambda p: p.evaluate("window.said") == 1,
)


def disabled(h, p):
    try:
        h.click(p.locator("#b"))
    except ValueError:
        p.evaluate("window.said=1")


case(
    "disabled button is reported",
    "<button id=b disabled>Buy</button>",
    disabled,
    lambda p: p.evaluate("window.said") == 1,
)
# Moving
case(
    "smooth scrolling",
    f"<style>html{{scroll-behavior:smooth}}</style>{SP.format(3500)}{B}{SP.format(2000)}",
    clk(),
    hit,
)
case(
    "scroll snap",
    f"<style>html{{scroll-snap-type:y mandatory}}section{{height:100vh;scroll-snap-align:start}}</style><section></section><section></section><section>{B}</section><section></section>",
    clk(),
    hit,
)
case(
    "eased wheel library",
    f"<body style='margin:0'>{SP.format(3000)}{B}{SP.format(3000)}<script>let t=0;addEventListener('wheel',e=>{{e.preventDefault();t=Math.max(0,Math.min(t+e.deltaY,document.body.scrollHeight-innerHeight))}},{{passive:false}});(function f(){{scrollTo(0,scrollY+(t-scrollY)*.07);requestAnimationFrame(f)}})()</script>",
    clk(),
    hit,
)
case(
    "layout shift while moving",
    f"<div id=ad></div>{SP.format(300)}{B}<script>addEventListener('mousemove',()=>setTimeout(()=>ad.style.height='120px',90),{{once:true}})</script>",
    clk(),
    hit,
)
case(
    "image above loads late",
    f"<div id=ad></div>{SP.format(2500)}{B}{SP.format(2000)}<script>addEventListener('scroll',()=>setTimeout(()=>ad.style.height='500px',450),{{once:true}})</script>",
    clk(),
    hit,
)
case(
    "sliding in",
    f"<style>@keyframes s{{from{{transform:translateX(700px)}}}}#d{{animation:s .9s ease-out}}</style><div id=d>{B}</div>",
    clk(),
    hit,
)
case(
    "appears late",
    f"<div id=r></div><script>setTimeout(()=>r.innerHTML=`{B}`,700)</script>",
    clk(),
    hit,
)
case(
    "rerendered on hover",
    f"<div id=r>{B}</div><script>r.onmouseover=e=>{{if(!window.d&&e.target.id=='b'){{d=1;r.innerHTML=r.innerHTML}}}}</script>",
    clk(),
    hit,
)
case(
    "infinite list grows",
    f"<body><div id=l></div>{B}{SP.format(200)}<script>const add=()=>{{for(let i=0;i<10;i++)l.insertAdjacentHTML('beforeend','<p style=height:60px>x')}};add();let n=0;addEventListener('scroll',()=>{{if(n<3&&innerHeight+scrollY>document.body.scrollHeight-300){{n++;setTimeout(add,150)}}}})</script>",
    clk(),
    hit,
)
# Shapes
case(
    "wrapped link",
    "<div style='width:300px;font:16px sans-serif'>Some words that come before it and then <a id=b href='#x' onclick='window.hit=1'>the link that wraps</a> and more after</div>",
    clk(),
    hit,
)
case(
    "rotated",
    "<div style='padding:150px'><button id=b style='transform:rotate(45deg);width:240px;height:30px' onclick='window.hit=1'>T</button></div>",
    clk(),
    hit,
)
case(
    "round button",
    "<button id=b style='border-radius:50%;width:60px;height:60px;border:0' onclick='window.hit=1'>+</button>",
    clk(),
    hit,
)
case(
    "scaled",
    f"<div style='transform:scale(.5);transform-origin:0 0;height:200px;overflow:auto;width:300px'>{SP.format(900)}{B}{SP.format(900)}</div>",
    clk(),
    hit,
)
case(
    "scaled iframe",
    f"<iframe style='transform:scale(.5);transform-origin:0 0' width=600 height=400 srcdoc=\"{SP.format(1500)}<button id=b onclick='parent.hit=1'>T</button>{SP.format(900)}\"></iframe>",
    lambda h, p: h.click(p.frame_locator("iframe").locator("#b")),
    hit,
)
case(
    "css zoom",
    f"<body style='zoom:1.5'><div style='height:200px;overflow:auto;width:300px'>{SP.format(900)}{B}{SP.format(900)}</div>",
    clk(),
    hit,
)
case(
    "svg icon",
    "<svg width=80 height=80><path id=b d='M10 10 L70 10 L70 70' fill=none stroke=red stroke-width=6 onclick='window.hit=1'></path></svg>",
    clk(),
    hit,
)
case(
    "link around a block",
    "<a id=b href='#x' onclick='window.hit=1'><div style='height:80px;width:200px'>Card</div></a>",
    clk(),
    hit,
)
case(
    "link with a floated image",
    "<a id=b href='#x' onclick='window.hit=1'><img style='float:left;width:120px;height:80px'></a>",
    clk(),
    hit,
)
case(
    "display contents",
    "<div id=b style='display:contents' onclick='window.hit=1'><p style='width:200px'>Card</p></div>",
    clk(),
    hit,
)
case(
    "shadow dom",
    "<x-a></x-a><script>customElements.define('x-a',class extends HTMLElement{connectedCallback(){this.attachShadow({mode:'open'}).innerHTML='<div style=\"height:100px;overflow:auto\"><div style=\"height:900px\"></div><button id=b>T</button></div>';this.shadowRoot.querySelector('button').onclick=()=>window.hit=1}})</script>",
    clk(),
    hit,
)
case(
    "page wider than window",
    f"<div style='width:4000px'><div style='margin-left:2600px'>{B}</div></div>",
    clk(),
    hit,
)
case(
    "body is the scroller",
    f"<style>html{{height:100%;overflow:hidden}}body{{height:100%;overflow:auto;margin:0}}</style>{SP.format(2500)}{B}{SP.format(900)}",
    clk(),
    hit,
)
case(
    "overflow hidden carousel",
    "<div style='width:300px;overflow:hidden'><div style='width:900px;position:relative;height:50px'><button id=b style='position:absolute;left:600px'>T</button></div></div>",
    covered,
    lambda p: p.evaluate("window.said") == 1,
)
# Checkboxes
case(
    "hidden checkbox with label",
    "<style>input{position:absolute;opacity:0;width:0;height:0}label span{display:inline-block;width:20px;height:20px;border:1px solid}</style><label><input id=b type=checkbox><span></span> Agree</label>",
    clk(),
    lambda p: p.locator("#b").is_checked(),
)
case(
    "display none radio",
    "<style>input{display:none}</style><input id=b type=radio><label for=b>Express</label>",
    clk(),
    lambda p: p.locator("#b").is_checked(),
)
case(
    "clipped checkbox",
    "<style>input{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0);margin:-1px}</style><div style='padding:30px'><input id=b type=checkbox><label for=b>Agree</label></div>",
    clk(),
    lambda p: p.locator("#b").is_checked(),
)
case(
    "toggle covered by its slider",
    "<style>label{position:relative;display:inline-block;width:60px;height:34px}input{opacity:0;width:60px;height:34px}span{position:absolute;inset:0;background:#aaa}</style><label><input id=b type=checkbox><span></span></label>",
    clk(),
    lambda p: p.locator("#b").is_checked(),
)
case(
    "label with a link inside",
    "<label id=b><input type=checkbox id=c> I agree to the <a href='#terms' style='padding:0 60px'>terms and conditions</a></label>",
    lambda h, p: h.click(p.locator("#c")),
    lambda p: p.locator("#c").is_checked(),
)
# Fields
F = lambda t="", v="": lambda h, p: h.fill(p.locator("#i"), t)
case(
    "floating label",
    "<div style='position:relative'><input id=i style='width:200px;height:40px'><label for=i style='position:absolute;left:5px;top:10px'>Your name</label></div>",
    F("Ada"),
    val("#i", "Ada"),
)
case(
    "phone mask",
    "<input id=i><script>i.oninput=()=>{const d=i.value.replace(/\\D/g,'').slice(0,10);i.value=d.length>6?`(${d.slice(0,3)}) ${d.slice(3,6)}-${d.slice(6)}`:d.length>3?`(${d.slice(0,3)}) ${d.slice(3)}`:d}</script>",
    F("2125550142"),
    val("#i", "(212) 555-0142"),
)
case(
    "one box per digit",
    "<div id=o>"
    + "<input id=i maxlength=1 size=1>".replace("id=i", "id=i class=o")
    + "<input class=o maxlength=1 size=1>" * 5
    + "</div><script>const a=[...document.querySelectorAll('.o')];a.forEach((x,n)=>x.oninput=()=>x.value&&a[n+1]?.focus())</script>",
    lambda h, p: h.fill(p.locator("#i"), "482913"),
    lambda p: p.evaluate("a.map(x=>x.value).join('')") == "482913",
)
case("number", "<input id=i type=number value=3>", F("42.5"), val("#i", "42.5"))
case(
    "range slider",
    "<input id=i type=range min=0 max=100 value=50>",
    F("80"),
    val("#i", "80"),
)
case("color", "<input id=i type=color>", F("#ff8800"), val("#i", "#ff8800"))
case(
    "clears itself on focus",
    "<input id=i value=Search onfocus=\"this.value=''\">",
    F("cats"),
    val("#i", "cats"),
)
case(
    "field turns into another",
    "<div id=r><input id=i placeholder=Search readonly></div><script>i.onclick=()=>{setTimeout(()=>{r.innerHTML='<input id=i>';i.focus()},250)}</script>",
    F("cats"),
    val("#i", "cats"),
)
case(
    "unicode",
    "<input id=i>",
    F("Zoë 日本 👩‍👩‍👧 ñ €"),
    val("#i", "Zoë 日本 👩‍👩‍👧 ñ €"),
)
case(
    "rich text",
    "<div id=i contenteditable><p>old</p><p>text</p></div>",
    F("New words"),
    lambda p: p.locator("#i").inner_text().strip() == "New words",
)
case(
    "wrapper of a field",
    "<div id=i style='padding:12px;width:240px'><input id=j value=old></div>",
    F("new"),
    val("#j", "new"),
)
case(
    "label as target",
    "<label id=i>Name <input id=j value=old style='margin-left:80px'></label>",
    F("new"),
    val("#j", "new"),
)
case(
    "enter would send",
    "<textarea id=i></textarea><script>i.onkeydown=e=>{if(e.key=='Enter'&&!e.shiftKey){e.preventDefault();window.sent=i.value;i.value=''}}</script>",
    F("one\ntwo"),
    val("#i", "one\ntwo"),
)
case(
    "slow framework input",
    "<input id=i><script>let s='';i.addEventListener('input',()=>{const t=performance.now();while(performance.now()-t<60);})</script>",
    F("hello there"),
    val("#i", "hello there"),
)


def readonly(h, p):
    try:
        h.fill(p.locator("#i"), "x")
    except ValueError:
        p.evaluate("window.said=1")


case(
    "readonly field is reported",
    "<input id=i readonly value=a>",
    readonly,
    lambda p: p.evaluate("window.said") == 1,
)
case(
    "covered field is reported",
    "<input id=i value=a><div style='position:fixed;inset:0'></div>",
    readonly,
    lambda p: p.evaluate("window.said") == 1,
)
# Dropdowns
ITEMS = ["Peru", "Portugal", "Poland", "Spain"]
case(
    "dropdown with search box",
    "<div id=s role=combobox aria-expanded=false tabindex=0 style='width:200px;border:1px solid'>Pick</div><div id=l role=listbox hidden><input></div><script>const N="
    + str(ITEMS)
    + ";for(const n of N){const d=document.createElement('div');d.role='option';d.textContent=n;d.onclick=()=>{s.textContent=n;l.hidden=true};l.append(d)}s.onclick=()=>{l.hidden=!l.hidden;s.ariaExpanded=!l.hidden}</script>",
    lambda h, p: h.select(p.locator("#s"), "Poland"),
    lambda p: p.locator("#s").inner_text() == "Poland",
)
case(
    "virtual list",
    "<div id=s role=combobox aria-expanded=false style='width:200px;border:1px solid'>Pick</div><div id=l role=listbox hidden style='height:160px;overflow:auto;width:200px;position:relative'><div id=z style='height:12000px'></div></div><script>const draw=()=>{z.innerHTML='';const f=Math.floor(l.scrollTop/40);for(let k=f;k<f+6&&k<300;k++){const d=document.createElement('div');d.role='option';d.textContent='Item '+k;d.style='position:absolute;height:40px;width:180px;top:'+k*40+'px';d.onclick=()=>{s.textContent=d.textContent;l.hidden=true};z.append(d)}};l.onscroll=draw;s.onclick=()=>{l.hidden=!l.hidden;s.ariaExpanded=!l.hidden;draw()}</script>",
    lambda h, p: h.select(p.locator("#s"), "Item 40"),
    lambda p: p.locator("#s").inner_text() == "Item 40",
)
case(
    "types to filter",
    "<input id=s role=combobox aria-expanded=false aria-controls=l><div id=l role=listbox></div><script>const N="
    + str(ITEMS)
    + ";s.oninput=()=>{l.innerHTML='';s.ariaExpanded=true;setTimeout(()=>{l.innerHTML='';for(const n of N)if(s.value&&n.startsWith(s.value)){const d=document.createElement('div');d.role='option';d.textContent=n;d.onclick=()=>{s.value=n;l.innerHTML=''};l.append(d)}},300)}</script>",
    lambda h, p: h.select(p.locator("#s"), "Poland"),
    val("#s", "Poland"),
)
case(
    "list closes on blur",
    "<input id=s role=combobox aria-expanded=false><div id=l role=listbox hidden><div role=option>Peru</div><div role=option id=x>Poland</div></div><script>s.onfocus=()=>{l.hidden=false;s.ariaExpanded=true};s.onblur=()=>{l.hidden=true};x.onmousedown=e=>{e.preventDefault();s.value='Poland';l.hidden=true}</script>",
    lambda h, p: h.select(p.locator("#s"), "Poland"),
    val("#s", "Poland"),
)
# Hover menus and drags
MENU = "<style>ul{margin:0;padding:0;list-style:none;width:140px}li{position:relative;padding:8px;background:#ddd}li ul{display:none;position:absolute;left:140px;top:0}li:hover>ul{display:block}</style><div style='padding:40px'><ul><li id=m>File<ul><li>New</li><li>Open</li><li>Save</li><li>Print</li><li id=b onclick='window.hit=1'>Export</li></ul></li><li>Edit</li><li>View</li><li>Help</li><li>More</li></ul></div>"
case(
    "submenu beside it",
    MENU,
    lambda h, p: (h.move(p.locator("#m")), h.click(p.locator("#b"))),
    hit,
)
case(
    "menu that closes with a gap",
    "<style>#w{position:relative}#d{display:none;position:absolute;top:60px}#d.o{display:block}</style><div id=w><button id=m>Menu</button><div id=d><button id=b onclick='window.hit=1'>Item</button></div></div><script>let t;w.onmouseenter=()=>{clearTimeout(t);d.className='o'};w.onmouseleave=()=>t=setTimeout(()=>d.className='',300)</script>",
    lambda h, p: (h.move(p.locator("#m")), h.click(p.locator("#b"))),
    hit,
)
case(
    "sortable by mouse events",
    "<style>li{height:30px;width:200px}</style><ul id=u><li id=a>A</li><li>B</li><li>C</li><li id=z>D</li></ul><script>let g;u.onmousedown=e=>g=e.target;addEventListener('mouseup',e=>{if(g&&e.target.matches('li'))e.target.after(g);g=null})</script>",
    lambda h, p: h.drag(p.locator("#a"), p.locator("#z")),
    lambda p: "".join(p.locator("#u").inner_text().split()) == "BCDA",
)
case(
    "drag starts after a delay",
    "<div id=a style='width:80px;height:40px;background:red'></div><div id=z style='margin-top:200px;width:200px;height:90px;background:#ccc'></div><script>let t,r;a.onmousedown=e=>{e.preventDefault();t=setTimeout(()=>r=1,150)};z.onmouseup=()=>{if(r)window.hit=1}</script>",
    lambda h, p: (setattr(h, "speed", 1), h.drag(p.locator("#a"), p.locator("#z"))),
    hit,
)

case(
    "react-select like",
    "<div style='width:300px'><div style='position:relative;border:1px solid;height:38px;padding:8px'><div style='position:absolute;left:8px;right:8px;top:8px'>Select...</div><input id=i style='width:3px;border:0;opacity:0.01'></div></div>",
    F("abc"),
    val("#i", "abc"),
)
case(
    "text changes on hover",
    "<button onmouseenter=\"this.textContent='Unfollow'\" onmouseleave=\"this.textContent='Following'\" onclick='window.hit=1'>Following</button>",
    lambda h, p: h.click(p.locator("text=Following")),
    hit,
)
case(
    "card with buttons",
    "<div id=b style='width:300px;height:120px;border:1px solid' onclick=\"window.hit=event.target.tagName=='BUTTON'?9:1\">Card<br><button style='width:120px;height:60px'>Fav</button></div>",
    clk(),
    hit,
)
case(
    "list item with a link",
    "<ul><li id=b style='width:300px;padding:20px'><a href='#' onclick='window.hit=1' style='display:block;height:20px'>Open</a></li></ul>",
    clk(),
    hit,
)
case(
    "spinner goes away",
    f"{B}<div id=o style='position:fixed;inset:0;background:#fff8'>Loading</div><script>setTimeout(()=>o.remove(),1200)</script>",
    clk(),
    hit,
)
case(
    "enabled after a while",
    "<button id=b disabled onclick='window.hit=1'>Pay</button><script>setTimeout(()=>b.disabled=false,900)</script>",
    clk(),
    hit,
)
case(
    "native dialog with scroll",
    f"<dialog id=d style='height:200px;overflow:auto'>{SP.format(900)}{B}</dialog>{SP.format(3000)}<script>d.showModal()</script>",
    clk(),
    hit,
)
case(
    "scroll locked behind modal",
    f"<body style='overflow:hidden'>{SP.format(3000)}<div style='position:fixed;inset:0;overflow:auto'><div style='margin:60px auto;width:400px'>{SP.format(1500)}{B}{SP.format(300)}</div></div>",
    clk(),
    hit,
)
case(
    "sticky header in a panel",
    f"<div style='height:300px;overflow:auto;width:400px'><div style='position:sticky;top:0;height:110px;background:#ccc'>Head</div>{SP.format(30)}{B}{SP.format(2000)}</div><script>document.querySelector('div').scrollTop=100</script>",
    clk(),
    hit,
)
case(
    "collapsing header",
    f"<body style='margin:0'><div id=h style='position:sticky;top:0;height:200px;background:#ccc;transition:height .3s'></div>{SP.format(1800)}{B}{SP.format(3000)}<script>let y=0;onscroll=()=>{{h.style.height=scrollY>y?'60px':'200px';y=scrollY}}</script>",
    clk(),
    hit,
)
case(
    "tooltip follows the pointer",
    f"<div style='padding:100px'>{B}</div><div id=t style='position:fixed;background:#ff0;padding:4px;pointer-events:none'>tip</div><script>onmousemove=e=>{{t.style.left=e.clientX-5+'px';t.style.top=e.clientY-5+'px'}}</script>",
    clk(),
    hit,
)
case(
    "bouncing button",
    f"<style>@keyframes z{{from{{transform:translateY(0)}}to{{transform:translateY(14px)}}}}#b{{animation:z .5s infinite alternate;height:40px}}</style>{SP.format(100)}{B}",
    clk(),
    hit,
)
case(
    "marquee",
    "<style>@keyframes z{from{transform:translateX(0)}to{transform:translateX(500px)}}#b{animation:z 9s linear infinite;width:120px;height:40px}</style><button id=b onclick='window.hit=1'>Go</button>",
    clk(),
    hit,
)
case(
    "nested iframes",
    "<iframe width=500 height=300 srcdoc=\"<div style='height:900px'></div><iframe id=q width=400 height=200 srcdoc='&lt;div style=&quot;height:900px&quot;&gt;&lt;/div&gt;&lt;button id=b onclick=&quot;top.hit=1&quot;&gt;Target&lt;/button&gt;'></iframe>\"></iframe>",
    lambda h, p: (p.wait_for_timeout(200), h.click(p.frames[2].locator("#b"))),
    hit,
)
case(
    "iframe under a banner",
    f"<body style='margin:0'><div style='position:fixed;top:0;left:0;right:0;height:120px;background:#ccc'>Bar</div>{SP.format(900)}<iframe width=400 height=300 srcdoc=\"<button onclick='top.hit=1'>Target</button>\"></iframe>{SP.format(3000)}<script>scrollTo(0,850)</script>",
    lambda h, p: h.click(p.frame_locator("iframe").locator("button")),
    hit,
)
case(
    "iframe covered is reported",
    "<iframe width=400 height=300 srcdoc='<button>x</button>'></iframe><div style='position:fixed;inset:0;background:#0005'>Wall</div>",
    lambda h, p: covered2(h, p),
    lambda p: p.evaluate("window.said") == 1,
)


def covered2(h, p):
    try:
        h.click(p.frame_locator("iframe").locator("button"))
    except ValueError:
        p.evaluate("window.said=1")


case(
    "right to left page",
    "<html dir=rtl><div style='width:3000px'><button id=b onclick='window.hit=1' style='position:absolute;left:-900px;top:80px'>T</button></div>",
    clk(),
    hit,
)
case(
    "horizontal chips",
    "<div style='width:300px;overflow-x:auto;white-space:nowrap'>"
    + "".join(f"<button style='width:120px'>{i}</button>" for i in range(12))
    + "<button id=b onclick='window.hit=1'>Last</button></div>",
    clk(),
    hit,
)
case(
    "wheel turned sideways",
    "<div id=s style='width:300px;overflow-x:auto;white-space:nowrap'>"
    + "".join(f"<button style='width:120px'>{i}</button>" for i in range(12))
    + "<button id=b onclick='window.hit=1'>Last</button></div><script>s.addEventListener('wheel',e=>{e.preventDefault();s.scrollLeft+=e.deltaY||e.deltaX},{passive:false})</script>",
    clk(),
    hit,
)
case(
    "details",
    "<details><summary id=m>More</summary><button id=b onclick='window.hit=1'>In</button></details>",
    lambda h, p: (h.click(p.locator("#m")), h.click(p.locator("#b"))),
    hit,
)
case(
    "image map",
    "<img usemap=#x width=200 height=100 src='data:image/gif;base64,R0lGODlhAQABAAAAACwAAAAAAQABAAA='><map name=x><area id=b shape=rect coords='10,10,60,60' href='#z' onclick='window.hit=1'></map>",
    clk(),
    hit,
)
case(
    "svg button",
    "<svg width=200 height=80><g id=b onclick='window.hit=1' cursor=pointer><rect x=20 y=10 width=100 height=40 fill=teal /><text x=40 y=35>Go</text></g></svg>",
    clk(),
    hit,
)
case(
    "canvas",
    "<canvas id=b width=300 height=100 onclick='window.hit=1'></canvas>",
    clk(),
    hit,
)
case(
    "text span in a button",
    "<button onclick='window.hit=1' style='padding:20px'><span id=b style='pointer-events:none'>Go</span></button>",
    clk(),
    hit,
)
case(
    "tiny target",
    "<div style='padding:90px'><a id=b href='#' onclick='window.hit=1' style='display:inline-block;width:7px;height:7px;background:red'></a></div>",
    clk(),
    hit,
)
case(
    "textarea in a scrolling form",
    f"<div style='height:300px;overflow:auto'>{SP.format(800)}<textarea id=i rows=20>old</textarea>{SP.format(800)}</div>",
    F("new"),
    val("#i", "new"),
)
case(
    "editable with hidden textarea",
    "<div id=e style='position:relative;width:300px;height:100px;border:1px solid'><textarea id=i style='position:absolute;left:0;top:0;width:1px;height:1px;opacity:0'></textarea><pre id=o></pre></div><script>e.onclick=()=>i.focus();i.oninput=()=>o.textContent=i.value</script>",
    lambda h, p: h.fill(p.locator("#e"), "code"),
    val("#i", "code"),
)
case(
    "keyboard terminal",
    "<div id=i tabindex=0 style='width:300px;height:80px;border:1px solid'></div><script>i.onkeydown=e=>{if(e.key.length==1&&!e.ctrlKey&&!e.metaKey)i.textContent+=e.key}</script>",
    F("ls -l"),
    lambda p: p.locator("#i").inner_text() == "ls -l",
)
case(
    "password behind an icon",
    "<div style='position:relative;width:240px'><input id=i type=password style='width:240px'><button style='position:absolute;right:0;top:0'>show</button></div>",
    F("s3cret!"),
    val("#i", "s3cret!"),
)
case(
    "chips above the field",
    "<div style='display:flex;border:1px solid;width:300px'><button>a x</button><button>b x</button><input id=i style='flex:1;min-width:20px'></div>",
    F("new"),
    val("#i", "new"),
)
case(
    "search moves on focus",
    "<style>#i{position:absolute;left:300px;top:20px;width:80px;transition:all .3s}#i:focus{left:20px;width:500px}</style><input id=i>",
    F("shoes"),
    val("#i", "shoes"),
)
case(
    "datepicker by script",
    "<input id=i><div id=c hidden style='border:1px solid'>"
    + "".join(
        f"<button onclick='i.value={d};c.hidden=true'>{d}</button>"
        for d in range(1, 29)
    )
    + "</div><script>i.onfocus=()=>c.hidden=false</script>",
    lambda h, p: (
        h.click(p.locator("#i")),
        h.click(p.get_by_role("button", name="17", exact=True)),
    ),
    val("#i", "17"),
)
case(
    "confirm on leaving",
    "<a id=b href='about:blank#x' onclick='window.hit=1'>x</a><script>onbeforeunload=e=>e.preventDefault()</script>",
    clk(),
    hit,
)
case(
    "pointer events only",
    "<div id=b style='width:80px;height:40px;background:teal'></div><script>let d;b.onpointerdown=()=>d=performance.now();b.onpointerup=()=>{if(d)window.hit=1}</script>",
    clk(),
    hit,
)
case(
    "slider made of divs",
    "<div id=t style='position:relative;width:300px;height:8px;background:#ccc;margin:50px'><div id=k style='position:absolute;left:0;top:-6px;width:20px;height:20px;background:teal'></div></div><div id=z style='position:absolute;left:260px;top:40px;width:40px;height:30px;pointer-events:none'></div><script>let g;k.onpointerdown=e=>{g=1;k.setPointerCapture(e.pointerId)};k.onpointermove=e=>{if(g)k.style.left=e.clientX-68+'px'};k.onpointerup=()=>g=0</script>",
    lambda h, p: h.drag(p.locator("#k"), p.locator("#z")),
    lambda p: p.evaluate("parseInt(k.style.left)>170"),
)
case(
    "label covers a whole card",
    "<label style='display:block;width:300px;padding:30px;border:1px solid'><input type=radio id=b style='position:absolute;opacity:0'>Plan A <a href='#w'>details</a></label>",
    clk(),
    lambda p: p.locator("#b").is_checked(),
)
case(
    "switch role",
    "<button id=b role=switch aria-checked=false onclick=\"window.hit=1\" style='width:44px;height:24px;border-radius:12px'><span style='display:block;width:18px;height:18px;border-radius:9px;background:#888'></span></button>",
    clk(),
    hit,
)


# The wheel changes a number field with the focus instead of scrolling.
NUMBER = (
    "<script>addEventListener('wheel',()=>{{}})</script>"
    f"{SP.format(300)}<input id=y type=number{{}}>{SP.format(900)}{B}{SP.format(2000)}"
)


def after_a_number(act):
    def fill_first(h, p):
        h.fill(p.locator("#y"), "2027")
        act(h, p)

    return fill_first


kept = lambda p: p.locator("#y").input_value() == "2027"
moved = lambda p: kept(p) and p.evaluate("scrollY") > 200
WIDE = " style='width:100%;box-sizing:border-box'"
case(
    "scroll after a number",
    NUMBER.format(""),
    after_a_number(lambda h, p: h.scroll(5)),
    moved,
)
case(
    "browse after a number",
    NUMBER.format(""),
    after_a_number(lambda h, p: h.browse(5)),
    moved,
)
case(
    "scroll after a wide number",
    NUMBER.format(WIDE),
    after_a_number(lambda h, p: h.scroll(5)),
    moved,
)
case(
    "click after a number",
    NUMBER.format(""),
    after_a_number(clk()),
    lambda p: kept(p) and hit(p),
)
case(
    "number that passes under the pointer",
    NUMBER.format(""),
    after_a_number(lambda h, p: (h.move((60, 150), size=(4, 4)), h.browse(6))),
    moved,
)
case(
    "number in a scrolling panel",
    f"<div id=s style='height:300px;width:400px;overflow:auto'>{NUMBER.format('')}</div>",
    after_a_number(clk()),
    lambda p: kept(p) and hit(p) and p.evaluate("s.scrollTop") > 200,
)
case(
    "number in an iframe",
    f"<iframe id=f style='margin:40px;width:500px;height:400px' srcdoc=\"{NUMBER.format('').replace(chr(34), '&quot;')}\"></iframe>",
    lambda h, p: (
        h.fill(p.frame_locator("#f").locator("#y"), "2027"),
        h.click(p.frame_locator("#f").locator("#b")),
    ),
    lambda p: (
        p.frame_locator("#f").locator("#y").input_value() == "2027"
        and p.frames[1].evaluate("window.hit") == 1
    ),
)


# As on Greenhouse: the page scrolls smoothly, and the field of the dropdown is only as wide
# as its text and just below the window.
GREENHOUSE = """<style>html{scroll-behavior:smooth}
.control{display:flex;width:400px;height:38px;border:1px solid}
.select__input{width:3.48px;border:0;padding:0;outline:0}</style>
<div style='height:420px'></div>
<input id=y type=number aria-label='End date year'>
<div style='height:270px'></div>
<div class=control id=c><div style='width:0'></div>
<input class=select__input id=q role=combobox aria-expanded=false aria-haspopup=true></div>
<div id=m role=listbox hidden><div role=option>4.0</div><div role=option>100</div></div>
<div style='height:1500px'></div>
<script>addEventListener('wheel', () => {});
c.onmousedown = e => { e.preventDefault(); q.focus(); m.hidden = !m.hidden;
  q.setAttribute('aria-expanded', !m.hidden); };</script>"""
case(
    "greenhouse: scroll after the year",
    GREENHOUSE,
    after_a_number(lambda h, p: h.scroll(5)),
    moved,
)
case(
    "greenhouse: click the dropdown after the year",
    GREENHOUSE,
    after_a_number(clk("#q")),
    lambda p: kept(p) and p.locator("#m").is_visible(),
)


def close_the_menu(h, p):
    with pytest.raises(ValueError, match="an open menu, .*Escape"):
        h.click(p.locator("#b"))
    h.press("Escape")
    h.click(p.locator("#b"))


case(
    "menu of the dropdown above is open",
    "<div id=w><div style='height:38px;width:300px;border:1px solid'>Yes</div>"
    "<div id=m style='position:absolute;width:300px;background:#fff'>"
    "<div role=listbox style='height:120px'><div role=option>Yes</div></div></div></div>"
    f"<div style='margin-top:24px'>{B}</div>"
    "<script>onkeydown=e=>{if(e.key==='Escape')m.remove()}</script>",
    close_the_menu,
    hit,
)


def raises(message, act):
    def check(h, p):
        with pytest.raises(ValueError, match=message):
            act(h, p)

    return check


fill = lambda text: lambda h, p: h.fill(p.locator("#a"), text)
pick = lambda option: lambda h, p: h.select(p.locator("#a"), option)
# What takes the wheel
MAP = "<div id=m style='width:900px;height:500px'>map</div><script>m.addEventListener('wheel',e=>e.preventDefault(),{passive:false})</script>"
LIST = "<div id=m style='width:900px;height:500px;overflow:auto;overscroll-behavior:contain'><div style='height:90000px'></div></div>"
FRAME = """<iframe id=m style='width:900px;height:500px' srcdoc="<script>addEventListener('wheel',e=>e.preventDefault(),{passive:false})</script>"></iframe>"""


def after_clicking_it(h, p):
    h.click(p.locator("#m"))
    h.click(p.locator("#b"))


for name, thing in {"map": MAP, "list": LIST, "iframe": FRAME}.items():
    case(
        f"pointer is over a {name} that takes the wheel",
        f"{thing}{SP.format(2500)}{B}",
        after_clicking_it,
        hit,
    )
case(
    "map that fills the window",
    f"<body style='margin:0'><div id=m style='height:100vh'>map</div>{B}{SP.format(900)}<script>m.addEventListener('wheel',e=>e.preventDefault(),{{passive:false}})</script>",
    after_clicking_it,
    hit,
)


def past_the_suggestions(h, p):
    h.fill(p.locator("#a"), "Lis")
    with pytest.raises(ValueError, match="suggestions .*Escape or Tab"):
        h.fill(p.locator("#z"), "k")
    h.press("Tab")
    h.fill(p.locator("#z"), "k")


case(
    "suggestions cover the next field",
    "<input id=a oninput='l.hidden=false' onblur='l.hidden=true'><div id=l hidden style='position:absolute;background:#fff;width:200px;height:150px'><div>Lisbon</div></div><br><br><input id=z>",
    past_the_suggestions,
    lambda p: p.evaluate("[a.value, z.value]") == ["Lis", "k"],
)
case(
    "link in closed details is reported",
    "<details><summary>More</summary><a id=b href='#x'>Link</a></details>",
    raises("closed <details>", clk()),
    lambda p: True,
)
case(
    "footer of a very long page",
    f"{SP.format(60000)}{B}<script>window.keys=[];onkeydown=e=>keys.push(e.key)</script>",
    clk(),
    lambda p: hit(p) and p.evaluate("keys.join()") == "End",
)
case(
    "search field parked off the page",
    "<div onclick='a.focus()' style='width:200px;height:38px;overflow:hidden;position:relative;border:1px solid'>Pick<input id=a style='position:absolute;left:-10000px'></div>",
    fill("Bee"),
    val("#a", "Bee"),
)
case(
    "page locked behind a dialog is reported",
    f"<body style='overflow:hidden'>{SP.format(3000)}{B}",
    raises("cookie banner is open", clk()),
    lambda p: True,
)


def in_a_menu_of_a_menu(h, p):
    for name in "#one", "#two":
        h.move(p.locator(name))
    p.evaluate("shut()")  # Such as because the pointer was outside for too long.
    h.click(p.locator("#b"))


case(
    "menu in a menu closes on the way",
    """<style>div{position:absolute;background:#eee;width:120px}</style>
    <button id=one onmouseenter="m.hidden=false">One</button>
    <div id=m hidden style='left:8px;top:60px'><p id=two
     onmouseenter="n.hidden=false">Two</p></div>
    <div id=n hidden style='left:140px;top:60px'><p id=b onclick="window.hit=1">B</p></div>
    <script>const shut=()=>{m.hidden=n.hidden=true}</script>""",
    in_a_menu_of_a_menu,
    hit,
)
case(
    "menu that opens on hover is in the way",
    "<style>#n{width:200px;background:#ddd}#n div{display:none;position:absolute;z-index:9;left:0;top:30px;width:700px;height:300px;background:#eee}#n:hover div{display:block}</style>"
    f"<div id=n><p id=m style='margin:0;height:30px'>Products</p><div>All</div></div><p style='margin:100px'>{B}</p>",
    after_clicking_it,
    hit,
)
SCRIPTED = "<div id=l {} style='height:200px;width:300px;overflow:hidden'><div style='height:1500px'></div>{}<div style='height:400px'></div></div>"
WHEEL = "<script>l.addEventListener('wheel',e=>{l.scrollTop+=e.deltaY;e.preventDefault()},{passive:false})</script>"
case("list that a script scrolls", SCRIPTED.format("", B) + WHEEL, clk(), hit)
case(
    "dropdown that a script scrolls",
    "<div id=a role=combobox tabindex=0 onclick='l.hidden=false'>Pick</div>"
    + SCRIPTED.format(
        "role=listbox hidden", "<div role=option onclick='window.hit=1'>Peru</div>"
    )
    + WHEEL,
    pick("Peru"),
    hit,
)
case(
    "list that nothing scrolls is reported",
    SCRIPTED.format("", B) + SP.format(3000),
    raises("not shown", clk()),
    lambda p: True,
)
case(
    "link that is cut off",
    "<div style='width:120px;overflow:hidden;white-space:nowrap'><a id=b href='#x' onclick='window.hit=1'>A title that is much too long for the place that it has here</a></div>",
    clk(),
    hit,
)
for where, top in {"top": "0", "bottom": "350px"}.items():
    case(
        f"large banner at the {where}",
        f"<body style='margin:0'><div style='position:fixed;top:{top};height:300px;width:100%;background:#ccc'>Cookies</div>{SP.format(1000 if where == 'bottom' else 900)}{B}{SP.format(520)}<script>scrollTo(0,{600 if where == 'bottom' else 800})</script>",
        clk(),
        hit,
    )
case(
    "map in the scrolling part of an app",
    f"<body style='margin:0;overflow:hidden'><main style='height:100vh;overflow:auto'>{MAP}{SP.format(2500)}{B}{SP.format(900)}</main>",
    after_clicking_it,
    hit,
)
case(
    "wheel moves the page sideways",
    f"<body style='margin:0;overflow:hidden'><div id=x style='display:flex;width:6000px'><div style='width:5000px'></div>{B}</div><script>let t=0;addEventListener('wheel',e=>{{t=Math.min(0,t-e.deltaY);x.style.transform=`translateX(${{t}}px)`}})</script>",
    clk(),
    hit,
)
case(
    "iframe that never loads",
    f"<iframe loading=lazy style='margin-top:9000px' src='http://127.0.0.1:9/'></iframe>{B}",
    clk(),
    hit,
)
for name, style in {
    "translate": "translate:0 10px",
    "filter": "filter:blur(0)",
}.items():
    case(
        f"placed by a scroller with {name}",
        f"<div style='{style};width:500px;height:300px;overflow:auto'>{SP.format(2000)}<div style='position:absolute;top:1500px'>{B}</div></div>",
        clk(),
        hit,
    )
case(
    "clipped only sideways",
    f"<div style='overflow-x:clip;height:50px'><div style='position:relative;top:200px'>{B}</div></div>",
    clk(),
    hit,
)
case(
    "form with a field called children",
    f"<form style='display:contents' onsubmit='return false'><input name=children><input name=parentElement>{B}</form>",
    clk(),
    hit,
)


unchanged = lambda p: p.evaluate("a.value ?? ''") in ("", "x")
case(
    "tab in a text stays in the field",
    "<textarea id=a></textarea><input id=z>",
    fill("a\tb"),
    lambda p: p.evaluate("[a.value, z.value]") == ["a\tb", ""],
)
case(
    "tab in a line becomes a space",
    "<input id=a><input id=z>",
    fill("a\tb"),
    lambda p: p.evaluate("[a.value, z.value]") == ["a b", ""],
)
case("number with commas", "<input id=a type=number>", fill("1,000"), val("#a", "1000"))
for name, html, message, act in (
    ("words", "<input id=a type=number>", "only takes a number", fill("about 10")),
    ("no such day", "<input id=a type=date>", "does not take", fill("2023-02-31")),
    ("text for a select", "<select id=a><option>x</select>", "Use select", fill("x")),
    ("inert", "<div inert><input id=a></div>", "takes no clicks", fill("x")),
    (
        "hidden file",
        "<input id=a type=file hidden>",
        "file field",
        lambda h, p: h.upload(p.locator("#a"), __file__),
    ),
):
    case(f"{name} is reported", html, raises(message, act), unchanged)
case(
    "text for a checkbox is reported",
    "<input id=a type=checkbox>",
    raises("Use click", fill("yes")),
    lambda p: not p.locator("#a").is_checked(),
)
SIZES = "<select id=s><option>S<option>L</select>"
for name, html in {
    "label": f"<label id=a>Size {SIZES}</label>",
    "wrapper": f"<div id=a style='width:300px'>{SIZES}</div>",
}.items():
    case(f"select by its {name}", html, pick("L"), val("#s", "L"))
case(
    "hidden select is reported",
    "<select id=a hidden><option>x<option>L</select><div>x</div>",
    raises("page hides the <select>", pick("L")),
    unchanged,
)
OVER = "position:absolute;inset:0;width:100%;height:100%"
ZONE = f"""<div style="position:relative;width:300px;height:90px"><p><b id=a>Choose a file</b>
 or drop it</p><input id=f type=file style="{OVER};opacity:0"></div>"""
has_file = lambda p: p.evaluate("""() => {
 const all = root => [...root.querySelectorAll("*")].flatMap(
   e => [e, ...e.shadowRoot ? all(e.shadowRoot) : []]);
 return all(document).some(e => e.files?.length); }""")
choose = lambda h, p: h.upload(p.locator("#a"), __file__)
for name, html in {
    "over the text": ZONE,
    "far down": f"<div style='height:3000px'></div>{ZONE}",
    "in a web component": """<x-z><b id=a slot=t>Choose a file</b></x-z><script>
 customElements.define("x-z", class extends HTMLElement { connectedCallback() {
 this.attachShadow({mode: "open"}).innerHTML = `<div style="position:relative;width:300px;
 height:90px"><slot name=t></slot><input type=file style="OVER;opacity:0"></div>`; }})
 </script>""".replace("OVER", OVER),
    "below a button": ZONE.replace(
        "<p><b id=a>Choose a file</b>",
        "<button id=a style='position:absolute;inset:0;z-index:1' onclick='f.click()'>"
        "Choose</button><p>",
    ),
}.items():
    case(f"file field {name}", html, choose, has_file)
case(
    "a click is not on a file field that covers it",
    ZONE,
    raises("is covered by", lambda h, p: h.click(p.locator("#a"))),
    unchanged,
)
DROPDOWN = """<div id=a role=combobox tabindex=0 aria-expanded=false
 onclick="l.hidden=false">Pick</div><div id=l role=listbox hidden>
 <div role=option>FRANCE <small>Europe</small></div>
 <div role=option>PERU <small>America</small></div></div>
 <script>l.onclick=e=>{a.title=e.target.closest('[role=option]').innerText}</script>"""
peru = lambda p: p.locator("#a").get_attribute("title").startswith("PERU")
case("option with a description", DROPDOWN, pick("Peru"), peru)
case(
    "options of web components",
    """<div id=a role=combobox tabindex=0 aria-expanded=false onclick="l.hidden=false">Pick
    </div><div id=l hidden><x-o><b>France</b> <i>+33</i></x-o><x-o><b>Peru</b> <i>+51</i>
    </x-o></div><script>customElements.define("x-o", class extends HTMLElement {
    connectedCallback() { this.attachShadow({mode: "open"}).innerHTML =
    "<style>div{padding:4px}</style><div role=option><slot></slot></div>";
    this.onclick = () => { a.title = "PERU" + this.innerText; }; }})</script>""",
    pick("Peru"),
    lambda p: p.locator("#a").get_attribute("title").startswith("PERUPeru"),
)
case(
    "other options with that name are not shown",
    "<select style='position:absolute;clip:rect(0 0 0 0);width:1px;height:1px'><option>PERU"
    "</select><div style='overflow:hidden;height:0'><div role=option>Peru</div></div>"
    + DROPDOWN.replace("PERU <small>America</small>", "Peru"),
    pick("Peru"),
    lambda p: p.locator("#a").get_attribute("title") == "Peru",
)
case(
    "options of a menu",
    DROPDOWN.replace("listbox", "menu").replace("role=option", "role=menuitemradio"),
    pick("peru america"),
    peru,
)
case(
    "missing option is reported",
    DROPDOWN,
    raises("showed .*FRANCE Europe.*PERU America", pick("Spain")),
    unchanged,
)
case(
    "select in another case",
    "<select id=a><option>x<option>Peru</select>",
    pick("PERU"),
    val("#a", "Peru"),
)


@pytest.fixture(scope="module")
def browser():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as p:
        for options in ({}, {"channel": "chrome"}):
            try:
                browser = p.chromium.launch(**options)
                break
            except playwright.Error as error:
                reason = error
        else:
            pytest.skip(f"no browser: {reason}")
        yield browser
        browser.close()


@pytest.mark.parametrize("name", CASES)
def test_copes_with(browser, name):
    html, act, check = CASES[name]
    page = browser.new_page(viewport={"width": 1000, "height": 650})
    page.on("dialog", lambda dialog: dialog.dismiss())
    page.set_content("<!doctype html>" + html)
    act(Human(page, person(), rng=random.Random(1), speed=5), page)
    page.wait_for_timeout(120)
    assert check(page)
    page.close()
