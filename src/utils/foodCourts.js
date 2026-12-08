// Is a food court open right now? Times are campus wall-clock, so "now" is read in India time whatever the
// device is set to. Hours look like { monday: "07:00-10:30, 19:00-22:00", sunday: "" }.
export const DAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];
const DAY_MINUTES = 24 * 60;
const SOON = 30;

const minutes = (text) => Number(text.slice(0, 2)) * 60 + Number(text.slice(3, 5));

/** "7:00 pm" from minutes since midnight. */
export function clockText(total) {
  const hour = Math.floor(total / 60) % 24;
  const minute = total % 60;
  return `${hour % 12 || 12}:${String(minute).padStart(2, '0')} ${hour < 12 ? 'am' : 'pm'}`;
}

/** The weekday (0 = Monday) and minutes since midnight on campus. */
export function campusNow(date = new Date()) {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', weekday: 'long', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
      .formatToParts(date)
      .map((part) => [part.type, part.value])
  );
  return { day: DAYS.indexOf(parts.weekday.toLowerCase()), time: Number(parts.hour) * 60 + Number(parts.minute) };
}

// All opening windows from yesterday to a week ahead, in minutes counted from today's midnight, joined up
// where one runs into the next (24-hour days, or a window past midnight).
function windows(hours, today) {
  const list = [];
  for (let offset = -1; offset <= 7; offset += 1) {
    const text = hours?.[DAYS[(today + offset + 7) % 7]] || '';
    for (const window of text.split(',').map((part) => part.trim()).filter(Boolean)) {
      const [from, to] = window.split('-').map(minutes);
      const base = offset * DAY_MINUTES;
      list.push([base + from, base + (to > from ? to : to + DAY_MINUTES)]);
    }
  }
  list.sort((a, b) => a[0] - b[0]);
  return list.reduce((joined, [from, to]) => {
    const last = joined[joined.length - 1];
    if (last && from <= last[1]) last[1] = Math.max(last[1], to);
    else joined.push([from, to]);
    return joined;
  }, []);
}

/**
 * { open, soon, minutesLeft, text }. `text` reads "Till 9:00 pm", "Open 24 hours",
 * "Closed till 7:00 am" or "Closed till Mon 7:00 am".
 */
export function courtStatus(court, date = new Date()) {
  const { day, time } = campusNow(date);
  const all = windows(court.hours, day);
  const current = all.find(([from, to]) => from <= time && time < to);
  if (current) {
    const left = current[1] - time;
    const text = left > DAY_MINUTES ? 'Open 24 hours' : `Till ${clockText(current[1] % DAY_MINUTES)}`;
    return { open: true, soon: left <= SOON, minutesLeft: left, text };
  }
  const next = all.find(([from]) => from > time);
  if (!next) return { open: false, soon: false, minutesLeft: 0, text: 'Closed', opensAt: Infinity };
  const away = Math.floor(next[0] / DAY_MINUTES);
  const name = away >= 2 ? `${DAYS[(day + away) % 7].slice(0, 3).replace(/^./, (c) => c.toUpperCase())} ` : '';
  return { open: false, soon: false, minutesLeft: 0, text: `Closed till ${name}${clockText(next[0] % DAY_MINUTES)}`, opensAt: next[0] };
}
