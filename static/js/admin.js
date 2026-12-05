// The Account menu in the admin's top bar closes when you click anywhere else, or press Escape
const accountMenu = document.querySelector(".account-menu");

if (accountMenu) {
  document.addEventListener("click", function (event) {
    if (accountMenu.open && !accountMenu.contains(event.target)) accountMenu.open = false;
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && accountMenu.open) {
      accountMenu.open = false;
      accountMenu.querySelector("summary").focus();
    }
  });
}
