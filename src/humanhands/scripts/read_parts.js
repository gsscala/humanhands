// The kind of a field that is filled in part by part, and the order of its parts.
e => {
  if (e.tagName !== "INPUT") return null;
  const {type} = e;
  if (!["date", "time", "month", "week", "datetime-local", "color", "range"]
      .includes(type)) return null;
  const how = type === "date"
    ? {year: "numeric", month: "2-digit", day: "2-digit"}
    : {hour: "2-digit", minute: "2-digit"};
  const parts = new Intl.DateTimeFormat(navigator.language, how).formatToParts();
  return {type, order: parts.map(part => part.type),
    min: Number(e.min || 0), max: Number(e.max || 100)};
}
