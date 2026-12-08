// Runs before the first paint so reloading the Night Cravings section does not flash the day theme.
// Kept as a separate file (not inline) so the Content-Security-Policy can stay script-src 'self'.
if (window.location.pathname === '/night') document.documentElement.setAttribute('data-theme', 'night');
