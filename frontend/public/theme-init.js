(function () {
  var themes = [
    "default",
    "professional-light",
    "professional-dark",
    "corporate-blue",
    "slate",
    "midnight",
    "amoled",
    "graphite",
    "deep-purple",
    "cyberpunk",
    "neon-green",
    "dracula",
    "sunset",
    "ocean",
    "forest",
    "emerald",
    "rose",
    "lavender",
    "cherry",
    "solarized",
    "minimal-white",
    "warm-cream",
    "soft-pastel",
    "nordic",
    "sandstone",
    "sage-peach",
    "indigo-marigold",
    "teal-coral",
    "plum-ivory",
    "navy-mustard",
    "forest-sand",
    "charcoal-lime",
    "burgundy-blush",
    "ocean-sunset",
    "slate-mint",
  ];
  var fonts = [
    "default",
    "inter",
    "poppins",
    "roboto",
    "space-grotesk",
    "outfit",
    "manrope",
    "montserrat",
    "nunito",
    "lato",
    "playfair-display",
    "fira-code",
  ];
  var darkThemes = [
    "professional-dark",
    "corporate-blue",
    "slate",
    "midnight",
    "amoled",
    "graphite",
    "deep-purple",
    "cyberpunk",
    "neon-green",
    "dracula",
    "sunset",
    "ocean",
    "forest",
    "emerald",
    "cherry",
  ];
  var theme = "default";
  var font = "default";
  try {
    var storedTheme = localStorage.getItem("portfolio_theme") || localStorage.getItem("ats-theme");
    var storedFont = localStorage.getItem("portfolio_font");
    if (storedTheme && themes.indexOf(storedTheme) !== -1) theme = storedTheme;
    if (storedFont && fonts.indexOf(storedFont) !== -1) font = storedFont;
  } catch (error) {}
  document.documentElement.setAttribute("data-theme", theme);
  document.documentElement.setAttribute("data-font", font);
  document.documentElement.setAttribute("data-scheme", darkThemes.indexOf(theme) !== -1 ? "dark" : "light");
})();
