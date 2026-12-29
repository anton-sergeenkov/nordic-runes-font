const text = document.getElementById("try");
// Переносы вокруг текста в HTML видны в редактируемом поле, поэтому убираем их
text.textContent = text.textContent.trim();
document
  .getElementById("size")
  .addEventListener("input", (event) =>
    text.style.setProperty("--size", event.target.value),
  );
document.getElementById("set").append(
  ...[
    ..."ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:;…!?'\"-–—·•/()+&#%@",
  ].map((char) => {
    const cell = document.createElement("span");
    cell.textContent = char;
    return cell;
  }),
);
