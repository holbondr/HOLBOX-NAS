(function(){
 const EN = localStorage.getItem("mininas-lang") === "en";
 const R=[
  [/\bPOZICE (\d+)\b/g, m => EN ? m.replace("POZICE", "BAY") : m],
  [/[A-Za-z0-9._%+-]+@(gmail\.com|seznam\.cz|[A-Za-z0-9.-]+\.[a-z]{2,})/g, "uzivatel@example.com"],
  [/Ondřej Holba|Ondrej Holba|Holba/g, () => (localStorage.getItem("mininas-lang") === "en" ? "My chat" : "Můj chat")],
  [/@?[A-Za-z0-9_]+_bot\b/gi, m => (m[0]==="@"?"@":"")+"muj_nas_bot"],
  [/\btail[0-9a-f]{6}\b/g, "tailnet"],
  [/\b100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.[0-9]{1,3}\.[0-9]{1,3}\b/g, "100.64.0.10"],
  [/\b([0-9A-F]{2}:){15,}[0-9A-F]{2}\b/g, "••:••:••:••:••:••:••:••:••:••:••:••:••:••:••:••"],
  [/\b([0-9a-f]{2}:){5}[0-9a-f]{2}\b/gi, "••:••:••:••:••:••"],
  // sériová čísla disků (hex, i zkrácená „…“): vidět jen poslední 4 znaky; systémový disk Samsung zvlášť
  [/\b(?=[0-9A-F]*[A-F])(?=[0-9A-F]*[0-9])[0-9A-F]{10,16}(?=…|\.\.\.|\b)/g, m => "••••" + m.slice(-4)],
  [/\bS1ZRNX0H9[0-9A-Z]*/g, "••••SYS1"],
  [/192\.168\.30\./g, "192.168.1."],
  [/archanas500/gi, "holbox"],
  [/\bARCHA\b/g, "POOL"], [/\bArcha\b/g, "Pool"],
  [/archanas/gi, "holbox"], [/archa-nas/g, "holbox-nas"], [/\barcha\b/g, "nas"],
  [/tailscale-cloudflared/g, "server"], [/POCO X7 Pro/g, "telefon"],
  [/Fotky-Nemazat/g, () => EN ? "Photos" : "Fotky"], [/\brousal\b/g, () => EN ? "Documents" : "Dokumenty"],
  // modely disků a USB adaptérů – na webu bez značek
  [/KINGSTON SA400S37480G/g, "SATA SSD 480GB"], [/CT250MX500SSD1/g, "SATA SSD 250GB"], [/MTFDDAK256MBF-1AN15ABHA/g, "SATA SSD 256GB"],
  [/ASMedia AXAGON External Enclosure|AXAGON External Enclosure/g, () => EN ? "USB SATA enclosure" : "USB rámeček SATA"],
  [/127\.0\.0\.1/g, "192.168.1.192"],
  [/holba-net\.cz/g, "example.cz"],
  [/\bssh-ed25519 [A-Za-z0-9+\/=]+/g, "ssh-ed25519 ••••••••••••••••"],
  [/\b[0-9]{6,12}:[A-Za-z0-9_-]{30,}\b/g, "••••••••:••••••••••••"],
 ];
 const fix = s => R.reduce((a,[re,to]) => a.replace(re,to), s);
 function walk(root){
  const w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT); let n;
  while((n=w.nextNode())){ const v=fix(n.nodeValue); if(v!==n.nodeValue) n.nodeValue=v; }
  (root.querySelectorAll?root.querySelectorAll("input,textarea"):[]).forEach(i=>{
    if(i.type==="password"&&i.value) i.value="••••••••";
    else { const v=fix(i.value||""); if(v!==i.value) i.value=v; }
    if(i.placeholder){ const p=fix(i.placeholder); if(p!==i.placeholder) i.placeholder=p; }
  });
  (root.querySelectorAll?root.querySelectorAll("a[href]"):[]).forEach(a=>{ const h=fix(a.getAttribute("href")); if(h!==a.getAttribute("href")) a.setAttribute("href",h); });
 }
 new MutationObserver(()=>walk(document.body)).observe(document.documentElement,{childList:true,subtree:true,characterData:true});
 setInterval(()=>document.body&&walk(document.body),300);
})();
