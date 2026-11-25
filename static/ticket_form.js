// Link the ticket being logged to a past fault, without losing what has been typed.
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-repeat-of]");
  if (!button) return;
  document.getElementById("id_recurrence_of").value = button.dataset.repeatOf;
  const notice = document.getElementById("repeat-notice");
  notice.textContent = `Linked as a repeat of ${button.dataset.repeatName}.`;
  notice.hidden = false;
});
