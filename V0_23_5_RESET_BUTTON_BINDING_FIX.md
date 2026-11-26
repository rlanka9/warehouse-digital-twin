# v0.23.5 Reset Button Binding Fix

Root cause: the page declared a JavaScript function named `reset()` and also an HTML button with `id="reset"`. The bare identifier `reset` resolved to the function, so statements such as `reset.onclick=hardReset` attached an `onclick` property to the function object instead of the DOM button. The visible Reset button therefore had no effective click handler.

Fix: bind Reset explicitly with `document.getElementById("reset").onclick = hardReset`. The legacy binding is explicit as well, and Python DES authority overwrites it with `hardReset`.
