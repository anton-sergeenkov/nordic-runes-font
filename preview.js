const text = document.getElementById("try");
// Переносы вокруг текста в HTML видны в редактируемом поле, поэтому убираем их
text.textContent = text.textContent.trim();

// Латиница, кириллица, цифры и знаки стоят отдельными группами
for (const chars of [
  "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
  "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ",
  "0123456789",
  ".,:;…!?'\"«»-–—·•/()+&#%@№₽",
]) {
  const group = document.createElement("div");
  group.className = "set mb-4";
  group.append(
    ...[...chars].map((char) => {
      const cell = document.createElement("span");
      cell.className = "border rounded text-center py-3";
      cell.textContent = char;
      return cell;
    }),
  );
  document.getElementById("set").append(group);
}
