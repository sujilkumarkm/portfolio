const rejectionDialog = document.querySelector(".rejection-dialog");
const rejectionReason = document.getElementById("id_rejection_reason");
const applicationStage = document.getElementById("id_stage");

if (rejectionDialog && rejectionReason && applicationStage && rejectionDialog.showModal) {
    const applicationForm = rejectionReason.form;
    const dialogForm = rejectionDialog.querySelector("form");
    const dialogReason = dialogForm.querySelector("textarea");
    let confirmed = false;
    let saveButton = null;

    applicationForm.addEventListener("submit", event => {
        const skipPrompt = confirmed || applicationStage.value !== "rejected" ||
            (rejectionDialog.dataset.originalStage === "rejected" && rejectionReason.value.trim());
        confirmed = false;
        if (skipPrompt) return;

        event.preventDefault();
        saveButton = event.submitter;
        dialogReason.value = rejectionReason.value;
        dialogReason.setCustomValidity("");
        rejectionDialog.showModal();
    });

    dialogReason.addEventListener("input", () => dialogReason.setCustomValidity(""));
    dialogForm.querySelector("[data-cancel]").addEventListener("click", () => rejectionDialog.close());
    dialogForm.addEventListener("submit", event => {
        event.preventDefault();
        const reason = dialogReason.value.trim();
        if (!reason) {
            dialogReason.setCustomValidity("Enter a reason for rejection.");
            dialogReason.reportValidity();
            return;
        }

        rejectionReason.value = reason;
        rejectionDialog.close();
        confirmed = true;
        applicationForm.requestSubmit(saveButton || undefined);
        confirmed = false;
    });
}
