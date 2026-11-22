/* AGORA UI - tema (A3-09b). Se carga en el <head> sin defer: el tema se aplica
   antes de pintar y no parpadea el otro. El listener del boton esta en util.js,
   porque aqui el boton del header aun no existe. */
const TEMAS = ["claro", "oscuro", "sistema"];

function temaGuardado() {
  try {
    const t = localStorage.getItem("agora-tema");
    return TEMAS.includes(t) ? t : "sistema";
  } catch (e) {
    return "sistema";  /* sin almacenamiento: tema del sistema */
  }
}

function aplicarTema(t) {
  if (!TEMAS.includes(t)) t = "sistema";
  try {
    localStorage.setItem("agora-tema", t);
  } catch (e) { /* sin almacenamiento: no hay error */ }
  if (t === "sistema") document.documentElement.removeAttribute("data-tema");
  else document.documentElement.setAttribute("data-tema", t);
  const b = document.getElementById("chip-tema");
  if (b) b.textContent = "Tema: " + (t === "claro" ? "Claro" : t === "oscuro" ? "Oscuro" : "Sistema");
}

aplicarTema(temaGuardado());
