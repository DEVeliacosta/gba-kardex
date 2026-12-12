document.addEventListener("DOMContentLoaded", () => {

    const form = document.getElementById("movement-form");

    if (!form) {
        return;
    }

    const movementType = document.getElementById(
        "id_movement_type"
    );

    const pallet = document.getElementById(
        "id_pallet"
    );

    const incomingTypes = [
        "receipt",
        "production_in",
        "iqf_in",
        "adjustment_in",
    ];

    const outgoingTypes = [
        "production_out",
        "shipment",
        "adjustment_out",
    ];

    const productionTypes = [
        "production_in",
        "production_out",
    ];

    const adjustmentTypes = [
        "adjustment_in",
        "adjustment_out",
    ];

    function toggleField(name, visible, required = false) {

        const wrapper = document.getElementById(
            `field-${name}`
        );

        const field = document.getElementById(
            `id_${name}`
        );

        if (!wrapper || !field) {
            return;
        }

        wrapper.classList.toggle(
            "d-none",
            !visible
        );

        field.disabled = !visible;

        field.required = visible && required;
    }

    function updateFields() {

        const type = movementType.value;

        const incoming = incomingTypes.includes(type);

        const outgoing = outgoingTypes.includes(type);

        const transfer = type === "transfer";

        const detector = type === "detector";

        const production = productionTypes.includes(type);

        const adjustment = adjustmentTypes.includes(type);

        const shipment = type === "shipment";

        const iqf = type === "iqf_in";

        const createPallet = incoming && !pallet.value;

        toggleField(
            "pallet",
            true,
            !incoming
        );

        toggleField(
            "new_pallet_code",
            createPallet,
            createPallet
        );

        toggleField(
            "product",
            createPallet,
            createPallet
        );

        toggleField(
            "source_warehouse",
            outgoing || transfer || detector,
            outgoing || transfer || detector
        );

        toggleField(
            "destination_warehouse",
            incoming || transfer,
            incoming || transfer
        );

        toggleField(
            "purchase_order",
            shipment,
            shipment
        );

        toggleField(
            "production_reference",
            production,
            production
        );

        toggleField(
            "movement_at",
            !iqf,
            !iqf
        );

        toggleField(
            "reason",
            adjustment,
            adjustment
        );
    }

    movementType.addEventListener(
        "change",
        updateFields
    );

    pallet.addEventListener(
        "change",
        updateFields
    );

    updateFields();

    form.addEventListener("submit", () => {

        const button = document.getElementById(
            "submit-movement"
        );

        button.disabled = true;

        button.textContent = "Registrando...";

    });

    window.addEventListener("pageshow", () => {

        const button = document.getElementById(
            "submit-movement"
        );

        button.disabled = false;

        button.textContent = "Registrar movimiento";

    });

});
