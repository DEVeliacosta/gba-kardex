document.addEventListener("DOMContentLoaded", () => {

    const button = document.getElementById(
        "add-order-line"
    );

    const container = document.getElementById(
        "order-lines"
    );

    const template = document.getElementById(
        "empty-order-line"
    );

    const totalForms = document.getElementById(
        "id_lines-TOTAL_FORMS"
    );

    const maxForms = document.getElementById(
        "id_lines-MAX_NUM_FORMS"
    );

    if (!button || !container || !template || !totalForms) {
        return;
    }

    function updateUnit(row) {

        const product = row.querySelector(
            'select[name$="-product"]'
        );

        const unit = row.querySelector(
            '[data-role="product-unit"]'
        );

        if (!product || !unit) {
            return;
        }

        const selectedOption = (
            product.selectedOptions[0]
        );

        unit.textContent = (
            selectedOption?.dataset.unit || "—"
        );
    }

    container.querySelectorAll(
        ".order-line"
    ).forEach(updateUnit);

    container.addEventListener("change", (event) => {

        if (!event.target.matches(
            'select[name$="-product"]'
        )) {
            return;
        }

        const row = event.target.closest(
            ".order-line"
        );

        if (row) {
            updateUnit(row);
        }

    });

    button.addEventListener("click", () => {

        const index = Number(totalForms.value);

        const maximum = Number(
            maxForms?.value || 20
        );

        if (index >= maximum) {
            return;
        }

        const html = template.innerHTML.replace(
            /__prefix__/g,
            String(index)
        );

        container.insertAdjacentHTML(
            "beforeend",
            html
        );

        totalForms.value = index + 1;

        updateUnit(
            container.lastElementChild
        );

        if (Number(totalForms.value) >= maximum) {

            button.disabled = true;

        }

    });

});
