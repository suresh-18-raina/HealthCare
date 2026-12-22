document.addEventListener("DOMContentLoaded", () => {
  const sidebar = document.getElementById("mvSidebar");
  const toggleBtn = document.getElementById("mvToggleSidebar");
  if (toggleBtn && sidebar) {
    toggleBtn.addEventListener("click", () => {
      sidebar.classList.toggle("collapsed");
    });
  }

  // Toggle insurance policy fields on the Create Person form
  const insuranceSelect = document.getElementById("has_insurance");
  const insuranceSection = document.getElementById("insuranceFieldsSection");
  if (insuranceSelect && insuranceSection) {
    const syncInsurance = () => {
      const active = insuranceSelect.value === "yes";
      insuranceSection.style.display = active ? "block" : "none";
      insuranceSection.querySelectorAll("input, select").forEach((el) => {
        if (el.dataset.requiredWhenInsured === "true") {
          el.required = active;
        }
      });
    };
    insuranceSelect.addEventListener("change", syncInsurance);
    syncInsurance();
  }
});