# Uso de Claude para Waybar

Botón para Waybar (Hyprland) con el uso de tu plan de Claude, que abre un panel con los límites, los tokens, los modelos y los proyectos.

![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-blue)
![Hyprland](https://img.shields.io/badge/Hyprland-Wayland-58e1ff?logo=hyprland&logoColor=white)
![Waybar](https://img.shields.io/badge/Waybar-m%C3%B3dulo%20custom-5e81ac)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab?logo=python&logoColor=white)
![GTK 4](https://img.shields.io/badge/GTK-4-7fe719?logo=gtk&logoColor=white)
![Linux](https://img.shields.io/badge/plataforma-Linux-fcc624?logo=linux&logoColor=black)

<img src="docs/images/panel.png" width="479" alt="El módulo en la barra de Waybar, junto a otros módulos, con datos de ejemplo">

> **Proyecto personal y no oficial.** No tiene relación con Anthropic. Lo hice para mí mismo y solo lo he probado en mi equipo (CachyOS con Hyprland y plan Pro). Sigue el mismo esquema que mis otros módulos, como [g733-battery-waybar](https://github.com/Rafael-Ibarra-Beltran/g733-battery-waybar) y [aj159-battery-waybar](https://github.com/Rafael-Ibarra-Beltran/aj159-battery-waybar).

![Panel de detalle, con datos de ejemplo](docs/images/popup.png)

## Características

- **En la barra**, el logo y el porcentaje usado de la ventana de 5 horas. Si la de 7 días está en un nivel de aviso más alto, muestra esa.
- **Resumen al pasar el cursor**: las dos ventanas y cuándo se reinician.
- **Panel** al hacer clic:
  - Límites de 5 horas y 7 días, con su reinicio y a qué porcentaje llegarías con el ritmo actual.
  - Tokens de hoy, 7 días o 30 días, con gráfica por hora o por día.
  - Entrada, salida, caché escrita y caché leída.
  - Lo que costaría ese uso en la API y el número de sesiones.
  - Los modelos y los proyectos que más gastan.
- **Avisos por color**: amarillo desde el 70 % y rojo desde el 90 %.
- **Todo local**: no usa la red ni lee tus credenciales.

## Stack tecnológico

- **Python 3**: el módulo, el panel y los cálculos. El módulo de la barra solo usa la biblioteca estándar.
- **GTK 4 (PyGObject) y gtk4-layer-shell**: el panel de detalle.
- **GdkPixbuf**: genera los PNG del logo al instalar.
- **Waybar**: módulo `custom` con salida JSON.
- **Hyprland**: `hyprctl` indica el monitor y la posición del cursor para colocar el panel.
- **Shell y jq**: el script que guarda los límites desde la statusline de Claude Code.

## Requisitos

- Hyprland y Waybar.
- Python 3.11 o posterior y `jq`.
- Claude Code con un plan de suscripción, que es el que tiene límites.
- Para el panel y el logo: `sudo pacman -S python-gobject gtk4 gtk4-layer-shell gdk-pixbuf2`.
- La fuente JetBrainsMono Nerd Font (el ícono de aviso es un glifo de Nerd Fonts).

## Instalación

1. Desde la carpeta del proyecto, ejecuta `./install.sh`. Copia el módulo a `~/.local/share/claude-waybar`.
2. Haz que Claude Code guarde los límites. Copia `extras/claude-usage-writer.sh` a `~/.claude/` y llámalo desde tu statusline en `~/.claude/settings.json`:

   ```json
   "statusLine": {
     "type": "command",
     "command": "sh ~/.claude/claude-usage-writer.sh"
   }
   ```

   Si ya tienes una statusline, pásale también a este script el JSON que recibe por stdin.
3. En `~/.config/waybar/config.jsonc`, añade `"custom/claude"` a `modules-right` y pega el bloque de [`waybar/config.jsonc`](waybar/config.jsonc).
4. Añade [`waybar/style.css`](waybar/style.css) a tus estilos. No es opcional: el logo sale de ahí.
5. Recarga Waybar: `pkill -x -SIGUSR2 waybar`.

Para actualizar, repite los pasos 1 y 5.

## Uso

Haz clic en el módulo para abrir el panel. Se cierra con Esc o con un clic fuera. **Ver uso en claude.ai** lo cierra y abre la página de uso en el navegador.

## El logo

Las capturas usan el logo de Claude, que es marca de Anthropic y no se incluye en el repo. Sin una imagen propia, el instalador dibuja un logo genérico. Para poner la tuya, guárdala como `~/.config/claude-waybar/logo.png` (o `logo.svg`), repite `./install.sh` y recarga Waybar. Se ve mejor si es cuadrada.

## Qué cuenta cada dato

| Dato | Alcance |
|------|---------|
| Límites de 5 horas y 7 días | Toda la cuenta, también claude.ai. Solo se actualizan mientras Claude Code está abierto. |
| Tokens, modelos y proyectos | Solo Claude Code en este equipo |

- El total de tokens es entrada + salida + caché escrita. La caché leída va aparte: es el mismo contexto releído en cada petición y taparía lo demás.
- Las consultas al advisor se suman con su propio modelo.
- El costo es una estimación con los precios públicos de la API. No es lo que pagas con un plan.
- El proyecto es la carpeta donde se abrió la sesión.
- Claude Code borra los registros antiguos (30 días por defecto), así que no hay un total histórico.

## Ajustes

| Qué | Dónde |
|-----|-------|
| Límites de los avisos | `WARNING` y `CRITICAL` en `src/claude_usage.py` |
| Precios por modelo | `PRICES` en `src/claude_usage.py` |
| Modelos y proyectos que se muestran | `TOP` en `src/claude-popup` |

Si un modelo no está en `PRICES`, sus tokens se cuentan pero el costo sale como "o más".

## Cómo funciona

| Archivo | Función |
|---------|---------|
| `src/claude_usage.py` | Lecturas y cálculos, compartidos por el módulo y el panel |
| `src/claude-waybar` | Módulo continuo de Waybar |
| `src/claude-popup` | Panel de detalle (GTK 4 + gtk4-layer-shell) |
| `src/render-logo` | Genera los PNG del logo al instalar |
| `extras/claude-usage-writer.sh` | Guarda los límites desde la statusline |

El módulo de la barra solo lee `~/.cache/claude-usage/usage.json`. Los registros de `~/.claude/projects` los lee el panel al abrirse, y guarda el resultado en `~/.cache/claude-waybar` para releer solo lo que cambió.

## Solución de problemas

| Síntoma | Solución |
|---------|----------|
| El módulo muestra "—" | La ventana ya se reinició o no hay datos: abre Claude Code y envía un mensaje. |
| El porcentaje sale atenuado | El dato tiene más de 15 minutos. Se actualiza al usar Claude Code. |
| No sale el logo | La regla `#custom-claude` debe ir después de cualquier otra que use `background:`. |
| El clic no abre el panel | Ejecuta `~/.local/share/claude-waybar/claude-popup` en una terminal para ver el error. |

## Desinstalación

Quita `"custom/claude"`, su bloque y sus estilos de la config de Waybar, recárgala y borra los archivos:

```sh
rm -r ~/.local/share/claude-waybar ~/.cache/claude-waybar
```

Quita también la llamada a `claude-usage-writer.sh` de tu statusline y borra ese script y `~/.cache/claude-usage`.

## Licencia

MIT. Consulta [LICENSE](LICENSE).
