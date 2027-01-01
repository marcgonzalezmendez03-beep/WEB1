"""Presentation-only components for the private Los Intocables admin."""
from pathlib import Path
from html import escape

NAV = (
    ("dashboard", "/admin", "Resumen"),
    ("matches", "/admin#partidos", "Partidos"),
    ("tournaments", "/admin/relampagos", "Relámpagos"),
    ("draft", "/admin/draft", "Draft"),
    ("intos", "/admin/intos", "INTOS"),
    ("captains", "/admin/capitanes", "Usuarios y clubes"),
    ("roster", "/admin/roster", "Plantilla"),
    ("news", "/admin/news", "Noticias"),
    ("media", "/?admin_view=media", "Media Hub"),
    ("monid", "/admin/monid", "Scouting y monitor"),
    ("season", "/?admin_view=season", "Season Reveal"),
    ("overlays", "/?admin_view=overlays", "Stream Overlays"),
)

CSS = """
@font-face{font-family:LI Display;src:url('/fonts/BarlowCondensed_700Bold.ttf') format('truetype');font-weight:700;font-display:swap}
:root{color-scheme:light;--ink:#101a36;--nav:#091b40;--blue:#214dd1;--sky:#a7c7ff;--paper:#f4f6fb;--line:#d6dfef;--muted:#526480}
*{box-sizing:border-box}
body.li-admin{margin:0;background:var(--paper);color:var(--ink);font:14px/1.5 Inter,system-ui,Arial,sans-serif}
.li-admin a{color:#1949bc;text-decoration:none;font-weight:650}
.li-admin a:hover{text-decoration:underline}
.li-admin :focus-visible{outline:3px solid #477bf6;outline-offset:3px}
.li-admin [hidden]{display:none!important}
.li-admin .admin-top{background:var(--nav);color:white;position:sticky;top:0;z-index:20;border-bottom:1px solid #263e72}
.li-admin .admin-top-inner{max-width:1600px;margin:auto;padding:12px 26px;display:flex;align-items:center;gap:12px;min-height:68px}
.li-admin .admin-mark{width:44px;height:44px;display:grid;place-items:center;flex:none;color:white;font:700 25px 'LI Display',Impact,sans-serif}
.li-admin .admin-mark img{width:100%;height:100%;object-fit:contain}
.li-admin .admin-brand{font-weight:800;letter-spacing:.045em;font-size:15px;line-height:1.2}
.li-admin .admin-brand small{color:#a7c7ff;display:block;font-size:10px;letter-spacing:.12em;margin-top:3px}
.li-admin .admin-top-links{margin-left:auto;display:flex;align-items:center;gap:18px}
.li-admin .admin-top a{color:#e4eeff;font-size:12px;white-space:nowrap}.li-admin .admin-top a.admin-mark{font-size:25px}
.li-admin .admin-shell{display:grid;grid-template-columns:220px minmax(0,1fr);max-width:1600px;margin:auto;min-height:calc(100vh - 68px)}
.li-admin .admin-sidebar{padding:27px 16px 24px 18px;background:#fff;border-right:1px solid var(--line);align-self:stretch}
.li-admin .admin-sidebar nav{position:sticky;top:94px;display:grid;gap:4px}
.li-admin .admin-nav-label{font-size:10px;color:var(--muted);font-weight:800;text-transform:uppercase;letter-spacing:.13em;margin:8px 12px}
.li-admin .admin-nav-link{display:flex;align-items:center;gap:10px;min-height:44px;padding:10px 12px;border-left:3px solid transparent;color:#324468;font-size:13px;font-weight:700;line-height:1.25}
.li-admin .admin-nav-link:hover{background:#edf1fa;text-decoration:none}
.li-admin .admin-nav-link[aria-current=page]{background:#e5edff;color:#1742b5;border-left-color:#214dd1}
.li-admin .admin-nav-link .nav-arrow{margin-left:auto;font-size:16px;opacity:.65}
.li-admin main{width:100%;min-width:0;padding:30px clamp(18px,3vw,40px) 56px}
.li-admin .admin-login{max-width:500px;margin:9vh auto 0}
.li-admin h1,.li-admin h2,.li-admin h3{margin:0 0 10px;color:var(--ink);line-height:1.1}
.li-admin h1{font:700 clamp(38px,5vw,62px)/.95 'LI Display','Barlow Condensed',Impact,sans-serif;text-transform:uppercase;letter-spacing:-.02em}
.li-admin h2{font:700 28px/1 'LI Display',Impact,sans-serif;text-transform:uppercase;letter-spacing:-.01em}
.li-admin h3{font-size:17px}
.li-admin p{margin:8px 0 14px;line-height:1.55}
.li-admin small,.li-admin .muted{color:var(--muted)}
.li-admin article,.li-admin .admin-fold,.li-admin .admin-box{background:white;border:1px solid var(--line);border-radius:4px;padding:clamp(16px,2.4vw,25px);margin:14px 0}
.li-admin input,.li-admin select,.li-admin textarea,.li-admin button{font:inherit;max-width:100%;min-width:0}
.li-admin input,.li-admin select,.li-admin textarea{border:1px solid #bac9e1;background:#fff;color:var(--ink);border-radius:4px;padding:10px 12px}
.li-admin input[type=checkbox]{accent-color:var(--blue)}
.li-admin input[type=hidden]{display:none}
.li-admin button,.li-admin .admin-button{display:inline-flex;align-items:center;justify-content:center;gap:8px;border:1px solid transparent;background:var(--blue);color:#fff;font-weight:750;border-radius:4px;padding:10px 15px;cursor:pointer;text-decoration:none}
.li-admin button:hover,.li-admin .admin-button:hover{background:#173ba8;color:white;text-decoration:none}
.li-admin button:disabled{opacity:.6;cursor:not-allowed}
.li-admin .admin-button.secondary{background:white;color:#1742b5;border-color:#c5d3eb}
.li-admin .admin-button.secondary:hover{background:#edf1fa}
.li-admin form{display:flex;gap:9px;flex-wrap:wrap;align-items:center}
.li-admin form label{max-width:100%;overflow-wrap:anywhere}
.li-admin .admin-intro{display:flex;justify-content:space-between;align-items:end;gap:14px;flex-wrap:wrap;margin-bottom:24px}
.li-admin .admin-intro p{color:var(--muted);margin:5px 0}
.li-admin .admin-hero{position:relative;overflow:hidden;padding:clamp(23px,3vw,36px);background:linear-gradient(115deg,#102b71,#214dd1 76%,#477bf6);color:white;display:flex;justify-content:space-between;align-items:end;gap:20px;flex-wrap:wrap;border-radius:4px;margin-bottom:20px}
.li-admin .admin-hero h1{color:#fff;margin:0;font-size:clamp(42px,5.6vw,78px)}
.li-admin .admin-hero p{color:#e4eeff;margin:8px 0 0;max-width:56ch}
.li-admin .admin-hero .admin-button{background:#fff;color:#143a96;border-color:white}
.li-admin .admin-hero .admin-button:hover{background:#e4eeff}
.li-admin .admin-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-bottom:22px}
.li-admin .admin-kpi{background:white;border:1px solid var(--line);border-top:3px solid #214dd1;padding:16px;min-width:0}
.li-admin a.admin-kpi:hover{border-color:#477bf6;text-decoration:none}
.li-admin .admin-kpi span{display:block;color:#526480;font-size:11px;font-weight:800;line-height:1.25}
.li-admin .admin-kpi strong{display:block;color:#102b71;font:700 clamp(36px,4vw,54px)/1 'LI Display',Impact,sans-serif;margin:8px 0 2px;font-variant-numeric:tabular-nums}
.li-admin .admin-kpi small{font-weight:500;display:block;font-size:11px}
.li-admin .admin-dashboard-grid{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:14px;align-items:start;margin-bottom:24px}
.li-admin .admin-dashboard-grid .admin-box{margin:0;height:100%}
.li-admin .admin-box-title{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:15px}
.li-admin .admin-box-title h2{margin:0}
.li-admin .admin-progress{display:flex;overflow:hidden;background:#e8eef8;height:12px;margin:19px 0 12px}
.li-admin .admin-progress span{background:#214dd1;display:block}
.li-admin .admin-progress span+span{background:#9fb7f5}
.li-admin .admin-progress-labels{display:flex;justify-content:space-between;gap:12px;color:#526480;font-size:12px;font-weight:650}
.li-admin .admin-progress-labels b{color:#102b71}
.li-admin .admin-quick{display:grid;gap:0}
.li-admin .admin-quick a{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:42px;border-top:1px solid var(--line);font-size:13px}
.li-admin .admin-quick a:first-child{border-top:0}
.li-admin .admin-actions{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,180px),1fr));gap:10px;margin:14px 0 24px}
.li-admin .admin-tile{background:white;border:1px solid var(--line);border-radius:4px;padding:17px;color:var(--ink);display:flex;flex-direction:column;gap:7px;min-width:0;min-height:120px;transition:border-color .15s,background .15s}
.li-admin .admin-tile:hover{border-color:#477bf6;background:#f9fbff;text-decoration:none}
.li-admin .admin-tile strong{font:700 24px/1 'LI Display',Impact,sans-serif;text-transform:uppercase;color:#102b71}
.li-admin .admin-tile p{margin:0;color:var(--muted);font-size:12px;font-weight:500}
.li-admin .admin-tile span:last-child{margin-top:auto;color:#214dd1;font-size:12px;font-weight:800}
.li-admin .admin-fold{padding:0;overflow:hidden;scroll-margin-top:85px}
.li-admin .admin-fold summary{display:flex;align-items:center;gap:12px;cursor:pointer;padding:18px;list-style:none}
.li-admin .admin-fold summary::-webkit-details-marker{display:none}
.li-admin .admin-fold summary::after{content:"+";font-size:24px;color:var(--blue);margin-left:auto}
.li-admin .admin-fold[open]>summary::after{content:"−"}
.li-admin .admin-fold summary strong{font-size:16px;overflow-wrap:anywhere}
.li-admin .admin-fold summary small{display:block;margin-top:3px}
.li-admin .admin-count{background:#e5edff;color:#1742b5;padding:5px 9px;border-radius:3px;font-size:11px;white-space:nowrap;font-weight:750}
.li-admin .admin-fold-body{padding:16px;border-top:1px solid var(--line);overflow-x:auto}
.li-admin .admin-toolbar{display:flex;gap:8px;flex-wrap:wrap;margin:15px 0}
.li-admin .admin-toolbar input{flex:1;min-width:min(100%,180px)}
.li-admin .admin-match{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,280px);align-items:center;gap:12px;border:1px solid var(--line);background:#f8faff;border-radius:4px;padding:12px;margin:7px 0}
.li-admin .admin-match strong{overflow-wrap:anywhere;display:block;margin-bottom:4px}
.li-admin .admin-match .score{font-size:20px;font-weight:900;white-space:nowrap;color:#102b71}
.li-admin .admin-match form{justify-content:flex-end}
.li-admin .admin-match form select{flex:1;min-width:100px;font-size:12px}
.li-admin .admin-match form button{font-size:12px}
.li-admin .admin-note{color:var(--muted);font-size:12px;margin:0 0 12px}
.li-admin .admin-tools{display:flex;gap:12px;flex-wrap:wrap;align-items:center}
.li-admin .admin-empty{color:var(--muted);padding:12px}
.li-admin .admin-fold-body table{width:100%;border-collapse:collapse;font-size:13px}
.li-admin .admin-fold-body th,.li-admin .admin-fold-body td{padding:8px;border-bottom:1px solid var(--line);text-align:left;overflow-wrap:anywhere}
.li-admin .admin-fold-body th{background:#e5edff;color:#102b71}
.li-admin .lt-report-actions a,.li-admin .lt-manual summary{background:#edf1fa;color:#1742b5;border-color:#c5d3eb}
.li-admin .lt-sync-notice{background:#edf1fa;color:#102b71;border-color:#c5d3eb}
.li-admin .lt-sync-notice.ok{background:#e7f6ec;color:#155d36;border-color:#a4d5b5}
.li-admin .lt-team-row{border-color:var(--line)}
.li-admin .lt-server-crest{background:#edf1fa;border-color:var(--line);color:#526480}
.li-admin form[action$='/remove'] button,.li-admin form[action$='/delete'] button,.li-admin button[value='0'][name=approved]{background:#a82c3d!important;color:white!important}
.li-admin .captain-row{display:flex;align-items:center;gap:14px;flex-wrap:wrap;padding:16px;border:1px solid var(--line);background:white;margin:8px 0}
.li-admin .captain-row .captain-identity{flex:1;min-width:150px;overflow-wrap:anywhere}
.li-admin .captain-identity strong,.li-admin .captain-identity small{display:block}
.li-admin .captain-state{font-size:11px;font-weight:800;padding:5px 9px;background:#edf1fa;color:#33496f;white-space:nowrap}
.li-admin .captain-state.pending{background:#fff0d6;color:#81510b}
.li-admin .captain-state.approved{background:#e6f4eb;color:#17633b}
.li-admin .captain-row form{margin-left:auto}
.li-admin .admin-login article{margin:0;padding:30px}
.li-admin .admin-login form{display:grid;gap:12px;margin-top:20px}
.li-admin .admin-login label{display:grid;gap:5px;font-weight:650}
.li-admin .admin-login input{width:100%}
@media(max-width:1020px){.li-admin .admin-shell{grid-template-columns:185px minmax(0,1fr)}.li-admin .admin-sidebar{padding:22px 10px}.li-admin .admin-kpi{padding:13px}.li-admin .admin-dashboard-grid{grid-template-columns:1fr}}
@media(max-width:760px){.li-admin .admin-top-inner{padding:10px 14px;gap:8px}.li-admin .admin-mark{width:37px;height:37px}.li-admin .admin-brand{font-size:13px}.li-admin .admin-brand small{font-size:8px}.li-admin .admin-top-links{gap:10px}.li-admin .admin-top-links a{font-size:11px}.li-admin .admin-shell{display:block}.li-admin .admin-sidebar{padding:8px 12px;border-right:0;border-bottom:1px solid var(--line)}.li-admin .admin-sidebar nav{display:flex;position:static;overflow-x:auto;gap:4px;padding-bottom:3px}.li-admin .admin-nav-label,.li-admin .nav-arrow{display:none}.li-admin .admin-nav-link{flex:none;padding:9px 10px;min-height:38px;border-left:0;border-bottom:3px solid transparent;white-space:nowrap}.li-admin .admin-nav-link[aria-current=page]{border-bottom-color:#214dd1}.li-admin main{padding:20px 12px 40px}.li-admin .admin-kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.li-admin .admin-hero{padding:24px 18px;align-items:start}.li-admin .admin-actions{grid-template-columns:repeat(2,minmax(0,1fr))}.li-admin .admin-match{grid-template-columns:minmax(0,1fr) auto}.li-admin .admin-match form{grid-column:1/-1}.li-admin .admin-fold-body{padding:10px}.li-admin .admin-fold summary{padding:13px}.li-admin .captain-row form{margin-left:0}.li-admin .captain-row{gap:10px;padding:12px}}
@media(max-width:365px){.li-admin .admin-top-links{gap:6px}.li-admin .admin-brand{font-size:11px}.li-admin .admin-top-links a{font-size:10px}.li-admin .admin-mark{width:30px;height:30px}.li-admin .admin-actions{grid-template-columns:1fr}}
@media(prefers-reduced-motion:reduce){.li-admin *{transition:none!important;scroll-behavior:auto!important}}
"""

def crest_markup():
    # Vite already bundles the official crest used by the home page.
    assets = Path(__file__).resolve().parent / "dist" / "assets"
    for size in (128, 256):
        logo = next(iter(sorted(assets.glob(f"escudo-{size}-*.png"))), None)
        if logo:
            return f'<img src="/assets/{escape(logo.name, quote=True)}" alt="Escudo de Los Intocables FC">'
    return '<span aria-label="Los Intocables FC">LI</span>'

def shell(content, section):
    private = section != "login"
    nav = ""
    if private:
        nav = '<aside class="admin-sidebar"><nav aria-label="Administración"><div class="admin-nav-label">Gestión del club</div>'
        for key, href, label in NAV:
            current = ' aria-current="page"' if key == section else ''
            nav += f'<a class="admin-nav-link" data-section="{key}" href="{href}"{current}>{label}<span class="nav-arrow" aria-hidden="true">›</span></a>'
        nav += '</nav></aside>'
    links = '<a href="/">Web oficial ↗</a>'
    if private:
        links += '<a href="/admin/logout">Cerrar sesión</a>'
    script = """
<script>
(function(){
const links=document.querySelectorAll('.admin-nav-link');
const fold=document.getElementById('partidos');
if(!fold)return;
function active(){
const match=location.hash==='#partidos';
for(const link of links){
if(link.dataset.section==='matches'||link.dataset.section==='dashboard'){
if((link.dataset.section==='matches')===match)link.setAttribute('aria-current','page');
else link.removeAttribute('aria-current');
}}
if(match)fold.open=true;
}
window.addEventListener('hashchange',active);
active();
})();
</script>"""
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Los Intocables FC · Panel de control</title><style>'+CSS+'</style></head>'
            '<body class="li-admin"><header class="admin-top"><div class="admin-top-inner"><a class="admin-mark" href="/" aria-label="Web oficial">'+crest_markup()+
            '</a><div class="admin-brand">LOS INTOCABLES FC<small>PANEL DE CONTROL</small></div><div class="admin-top-links">'+links+
            '</div></div></header><div class="'+('admin-shell' if private else 'admin-login')+'">'+nav+'<main id="contenido">'+content+'</main></div>'+script+'</body></html>')

def dashboard(total, pending):
    classified = total - pending
    progress = round(classified * 100 / total) if total else 0
    return f"""
<section class="admin-hero"><div><h1>Panel de control</h1><p>Gestiona las competiciones, la plantilla y la actividad de Los Intocables FC.</p></div>
<a class="admin-button" href="/admin/relampagos">Gestionar relámpagos →</a></section>
<section class="admin-kpis" aria-label="Resumen de partidos">
<a class="admin-kpi" href="#partidos"><span>PARTIDOS IMPORTADOS</span><strong>{total}</strong><small>Consultar historial</small></a>
<a class="admin-kpi" href="#partidos" data-match-filter="classified"><span>CLASIFICADOS</span><strong>{classified}</strong><small>Competición asignada</small></a>
<a class="admin-kpi" href="#partidos" data-match-filter="pending"><span>SIN CLASIFICAR</span><strong>{pending}</strong><small>Revisar pendientes →</small></a>
<div class="admin-kpi"><span>CLASIFICACIÓN COMPLETADA</span><strong>{progress}%</strong><small>{classified} de {total} partidos</small></div>
</section>
<div class="admin-dashboard-grid">
<section class="admin-box"><div class="admin-box-title"><h2>Gestión de partidos</h2><a href="#partidos">Ver todos →</a></div>
<div class="admin-progress" role="progressbar" aria-label="Partidos clasificados" aria-valuenow="{progress}" aria-valuemin="0" aria-valuemax="100"><span style="width:{progress}%"></span><span style="width:{100-progress if total else 0}%"></span></div>
<div class="admin-progress-labels"><span><b>{classified}</b> clasificados</span><span><b>{pending}</b> pendientes</span></div>
<form method="post" action="/admin/refresh" style="margin-top:20px"><button>Actualizar partidos FC 27</button><a href="/api/matches/import/status">Estado de importación ↗</a></form></section>
<section class="admin-box"><div class="admin-box-title"><h2>Acciones rápidas</h2></div><div class="admin-quick">
<a href="/admin/capitanes#solicitudes">Revisar solicitudes de capitán <span aria-hidden="true">→</span></a>
<a href="/admin/relampagos">Crear o gestionar torneo <span aria-hidden="true">→</span></a>
<a href="/admin/news">Crear noticia <span aria-hidden="true">→</span></a>
<a href="/admin/roster">Editar plantilla <span aria-hidden="true">→</span></a></div></section>
</div>
<h2>Administración del club</h2>
<div class="admin-actions">
<a class="admin-tile" href="/admin/draft"><strong>Draft</strong><p>Inscripciones, capitanes y picks.</p><span>Gestionar draft →</span></a>
<a class="admin-tile" href="/admin/intos"><strong>INTOS</strong><p>Saldo y premios de las cuentas del club.</p><span>Administrar monedas →</span></a>
<a class="admin-tile" href="/admin/relampagos"><strong>Relámpagos</strong><p>Equipos, sorteos, cruces y resultados.</p><span>Gestionar competiciones →</span></a>
<a class="admin-tile" href="/admin/capitanes"><strong>Usuarios y clubes</strong><p>Capitanes, aprobaciones y equipos EA.</p><span>Revisar solicitudes →</span></a>
<a class="admin-tile" href="/admin/roster"><strong>Plantilla</strong><p>Jugadores, dorsales y retratos.</p><span>Gestionar plantilla →</span></a>
<a class="admin-tile" href="/admin/news"><strong>Noticias</strong><p>Fotos, borradores y publicación.</p><span>Gestionar noticias →</span></a>
</div>
"""
