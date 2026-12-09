
// EmergencySwarm AI - Complete Frontend Logic

const $ = (id) => document.getElementById(id);

let allDisasters = [];
let activeFilter = "all";

// Shared HTML Element Creator
function createElement(tag, className, content) {
    const element = document.createElement(tag);

    if (className) {
        element.className = className;
    }

    if (content !== undefined && content !== null) {
        element.textContent = String(content);
    }

    return element;
}

// ---------------- DASHBOARD ----------------


async function loadDashboard() {
    try {
        const [dashboardResponse, disastersResponse] = await Promise.all([
            fetch("/api/dashboard"),
            fetch("/api/disasters")
        ]);

        if (!dashboardResponse.ok || !disastersResponse.ok) {
            throw new Error("Unable to load dashboard data.");
        }

        const dashboard = await dashboardResponse.json();
        const disasterData = await disastersResponse.json();

        allDisasters = disasterData.disasters || [];

        // Update dashboard cards
        updateDashboardCounts(dashboard);

        // Display disaster records
        renderDisasters();

        // Update sync time
        $("last-updated").textContent =
            "Last updated: " + new Date().toLocaleTimeString();

        // Hide error banner
        $("error-banner")?.classList.add("hidden");

    } catch (error) {
        showDashboardError(error.message);
    }
}


function findValue(obj, possibleKeys) {
    if (!obj || typeof obj !== "object") return undefined;

    for (const key of possibleKeys) {
        if (obj[key] !== undefined) return obj[key];
    }

    for (const value of Object.values(obj)) {
        if (value && typeof value === "object") {
            const result = findValue(value, possibleKeys);
            if (result !== undefined) return result;
        }
    }

    return undefined;
}

function updateDashboardCounts(data) {
        const countDisasters = findValue(data, [
        "disasters_count",
        "total_disasters", "disaster_count", "count_disasters"
    ]);

        const countRequests = findValue(data, [
        "pending_requests_count",
        "pending_requests", "total_pending_requests", "pending_request_count"
    ]);

        const countVehicles = findValue(data, [
        "available_vehicles_count",
        "available_vehicles", "total_available_vehicles"
    ]);

        const countInventory = findValue(data, [
        "inventory_records_count",
        "inventory_records", "total_inventory_records", "inventory_count"
    ]);

    $("count-disasters").textContent =
        countDisasters ?? allDisasters.length;

    $("count-requests").textContent = countRequests ?? "--";
    $("count-vehicles").textContent = countVehicles ?? "--";
    $("count-inventory").textContent = countInventory ?? "--";
}

function renderDisasters() {
    const container = $("disasters-list");
    if (!container) return;

    container.replaceChildren();

    const filtered = activeFilter === "all"
        ? allDisasters
        : allDisasters.filter(disaster =>
            String(disaster.type || disaster.disaster_type || "")
                .toLowerCase().includes(activeFilter)
        );

    if (filtered.length === 0) {
        container.appendChild(createElement(
            "p", "empty-state", "No disaster records found."
        ));
        return;
    }

        filtered.forEach(disaster => {
        const severity = String(disaster.severity || "unknown").toLowerCase();
        const status = String(disaster.status || "unknown").toLowerCase();
        const type = String(disaster.type || disaster.disaster_type || "incident");

        const card = createElement("article", `disaster-card card-${severity}`);

        // Top row: type badge + severity badge
        const top = createElement("div", "disaster-top");
        top.appendChild(createElement("span", "type-badge", type));
        top.appendChild(createElement(
            "span", `severity-badge severity-${severity}`, severity
        ));
        card.appendChild(top);

        // Title and location
        const title = disaster.title || disaster.name || "Disaster Scenario";
        card.appendChild(createElement("h3", "disaster-title", title));

        if (disaster.location) {
            card.appendChild(createElement(
                "p", "disaster-location", "📍 " + disaster.location
            ));
        }

        // Summary text
        if (disaster.summary) {
            card.appendChild(createElement(
                "p", "disaster-summary", disaster.summary
            ));
        }

        // Footer: population + status
        const footer = createElement("div", "disaster-footer");

        const pop = createElement("div", "disaster-stat");
        const popValue = Number(disaster.affected_population);
        pop.appendChild(createElement(
            "strong", "",
            Number.isFinite(popValue) ? popValue.toLocaleString() : "—"
        ));
        pop.appendChild(createElement("span", "", "People affected"));
        footer.appendChild(pop);

        footer.appendChild(createElement(
            "span", `status-tag status-${status}`, status
        ));
        card.appendChild(footer);

        // Small id line
        if (disaster.id) {
            card.appendChild(createElement(
                "p", "disaster-id", `${disaster.id} · SIMULATED`
            ));
        }

        container.appendChild(card);
    });
}

function showDashboardError(message) {
    const banner = $("error-banner");
    const errorMessage = $("error-message");

    if (banner) banner.classList.remove("hidden");
    if (errorMessage) errorMessage.textContent = message;
}

// ---------------- FILTERS ----------------

document.querySelectorAll(".filter-btn").forEach(button => {
    button.addEventListener("click", () => {
        document.querySelectorAll(".filter-btn").forEach(btn =>
            btn.classList.remove("active")
        );

        button.classList.add("active");
        activeFilter = button.dataset.filter || "all";

        renderDisasters();
    });
});

$("refresh-btn")?.addEventListener("click", loadDashboard);

// ---------------- BACKEND STATUS ----------------

async function checkBackend() {
    try {
        const response = await fetch("/api/health");

        if (!response.ok) throw new Error("Backend unavailable");

        $("backend-status").className = "status-pill status-online";
        $("backend-status-text").textContent = "Backend Connected";

    } catch {
        $("backend-status").className = "status-pill status-offline";
        $("backend-status-text").textContent = "Backend Offline";
    }
}

// ---------------- AGENT CONTROL CENTER ----------------

(() => {
    const impactBtn = $("impact-btn");
    const supplyBtn = $("supply-btn");
    const vehicleBtn = $("vehicle-btn");
    const fullWorkflowBtn = $("full-workflow-btn");

    const statusEl = $("agent-status");
    const resultsEl = $("agent-results");

    const buttons = [
        impactBtn, supplyBtn, vehicleBtn, fullWorkflowBtn
    ].filter(Boolean);

    function createElement(tag, className, content) {
        const element = document.createElement(tag);

        if (className) element.className = className;

        if (content !== undefined && content !== null) {
            element.textContent = String(content);
        }

        return element;
    }

    function renderSummary(summary) {
        if (!summary || typeof summary !== "object") return;

        const section = createElement("section", "result-section");
        section.appendChild(createElement("h3", "", "Agent Summary"));

        const grid = createElement("div", "agent-summary-grid");

        Object.entries(summary).forEach(([key, value]) => {
            const card = createElement("article", "agent-summary-card");

            card.appendChild(createElement(
                "span",
                "summary-label",
                key.replaceAll("_", " ")
            ));

            card.appendChild(createElement(
                "strong",
                "summary-value",
                typeof value === "object"
                    ? JSON.stringify(value)
                    : value
            ));

            grid.appendChild(card);
        });

        section.appendChild(grid);
        resultsEl.appendChild(section);
    }

        // Columns shown for each result section (other columns are hidden)
    const TABLE_COLUMNS = {
        assessments: ["request_id", "location", "requested_item", "requested_quantity", "unit", "priority_score", "priority_band", "status"],
        allocations: ["request_id", "requested_item", "requested_quantity", "allocated_quantity", "shortage_quantity", "unit", "allocation_status"],
        shortages: ["request_id", "requested_item", "shortage_quantity", "unit"],
        inventory_preview: ["item_name", "warehouse", "initial_quantity", "allocated_quantity", "remaining_quantity", "unit"],
        assignments: ["request_id", "requested_item", "vehicle_name", "vehicle_type", "required_cargo_kg", "vehicle_capacity_kg", "base_location"],
        unassigned_requests: ["request_id", "requested_item", "required_cargo_kg", "reason"],
        skipped_requests: ["request_id", "requested_item", "reason"],
        excluded_vehicles: ["name", "status", "reason"]
    };

    // Builds one table cell; shows colored badges for priority and status
    function buildCell(key, value) {
        const td = document.createElement("td");

        if (value === null || value === undefined || value === "") {
            td.textContent = "—";
            return td;
        }

        if (key === "priority_band" || key === "allocation_status") {
            td.appendChild(createElement(
                "span",
                `badge badge-${String(value).toLowerCase()}`,
                String(value).replaceAll("_", " ")
            ));
            return td;
        }

        td.textContent = typeof value === "object"
            ? JSON.stringify(value)
            : String(value);
        return td;
    }

    
    function renderTable(title, rows, sectionKey) {
        if (!Array.isArray(rows) || rows.length === 0) return;

        const section = createElement("section", "result-section");
        section.appendChild(createElement("h3", "", title));

        const wrapper = createElement("div", "agent-table-wrapper");
        const table = createElement("table", "agent-result-table");

        const allKeys = [...new Set(
            rows.flatMap(row =>
                row && typeof row === "object" ? Object.keys(row) : []
            )
        )];

        const preferred = TABLE_COLUMNS[sectionKey];
        const keys = preferred
            ? preferred.filter(key => allKeys.includes(key))
            : allKeys;

        const thead = document.createElement("thead");
        const header = document.createElement("tr");

        keys.forEach(key => {
            header.appendChild(createElement(
                "th", "", key.replaceAll("_", " ")
            ));
        });

        thead.appendChild(header);
        table.appendChild(thead);

        const tbody = document.createElement("tbody");

        rows.forEach(row => {
            const tr = document.createElement("tr");
            keys.forEach(key => tr.appendChild(buildCell(key, row?.[key])));
            tbody.appendChild(tr);
        });

        table.appendChild(tbody);
        wrapper.appendChild(table);
        section.appendChild(wrapper);
        resultsEl.appendChild(section);
    }
      function renderAgentData(data, append = false) {
        if (!append) resultsEl.replaceChildren();

        if (data.notice) {
            resultsEl.appendChild(createElement(
                "p", "result-notice", data.notice
            ));
        }

        if (data.data_mode) {
            resultsEl.appendChild(createElement(
                "span", "result-data-tag", data.data_mode
            ));
        }

        if (data.summary) renderSummary(data.summary);

        const sections = [
            ["assessments", "Impact Assessments"],
            ["allocations", "Supply Allocations"],
            ["shortages", "Supply Shortages"],
            ["inventory_preview", "Inventory Preview"],
            ["assignments", "Vehicle Assignments"],
            ["unassigned_requests", "Unassigned Requests"],
            ["skipped_requests", "Skipped Requests"],
            ["excluded_vehicles", "Unavailable Vehicles"]
        ];

        sections.forEach(([key, title]) => {
            renderTable(title, data[key], key);
        });

        if (data.prototype_assumptions) {
            const section = createElement("section", "result-section");
            section.appendChild(createElement(
                "h3", "", "Prototype Scoring Assumptions"
            ));

            const list = createElement("ul", "assumption-list");

            Object.entries(data.prototype_assumptions).forEach(
                ([key, value]) => {
                    list.appendChild(createElement(
                        "li",
                        "",
                        `${key.replaceAll("_", " ")}: ${value}`
                    ));
                }
            );

            section.appendChild(list);
            resultsEl.appendChild(section);
        }

        if (data.preview_only === true || data.files_modified === false) {
            resultsEl.appendChild(createElement(
                "p",
                "result-notice",
                "Preview only: original data files were not modified."
            ));
        }

        if (!data.summary && !data.notice &&
            !Object.keys(data).some(key => Array.isArray(data[key]))) {
            resultsEl.appendChild(createElement(
                "pre",
                "agent-raw-output",
                JSON.stringify(data, null, 2)
            ));
        }
    }

    async function runAgent(endpoint, agentName) {
          // Simulated dispatch approval panel (browser-only, nothing is saved)
    function renderDispatchPanel(supply, vehicle) {
        const assignments = vehicle.assignments || [];
        const inventory = supply.inventory_preview || [];

        const panel = createElement("section", "dispatch-panel");
        panel.appendChild(createElement(
            "h3", "workflow-agent-title", "4. Dispatch Approval"
        ));
        panel.appendChild(createElement(
            "p", "result-notice",
            `${assignments.length} deliveries are ready for approval. ` +
            "This is a simulation: nothing is sent and no files are changed."
        ));

        const approveBtn = createElement(
            "button", "btn-approve", "✔ Approve Dispatch (Simulation)"
        );
        approveBtn.type = "button";
        const outcome = createElement("div", "dispatch-outcome");

        panel.appendChild(approveBtn);
        panel.appendChild(outcome);

        approveBtn.addEventListener("click", () => {
            approveBtn.disabled = true;
            approveBtn.textContent = "✔ Dispatch Approved (Simulated)";
            outcome.replaceChildren();

            if (assignments.length === 0) {
                outcome.appendChild(createElement(
                    "p", "result-notice", "No deliveries to dispatch."
                ));
                return;
            }

            // Dispatch cards: one per vehicle
            const grid = createElement("div", "dispatch-grid");
            assignments.forEach(item => {
                const card = createElement("article", "dispatch-card");
                card.appendChild(createElement(
                    "strong", "", item.vehicle_name
                ));
                card.appendChild(createElement(
                    "span", "dispatch-route",
                    `→ ${item.request_id} · ${item.requested_item}`
                ));
                card.appendChild(createElement(
                    "span", "dispatch-cargo",
                    `${item.required_cargo_kg} kg · from ${item.base_location}`
                ));
                card.appendChild(createElement(
                    "span", "badge badge-allocated_full",
                    "available → dispatched"
                ));
                grid.appendChild(card);
            });
            outcome.appendChild(grid);

            // Stock before -> after
            outcome.appendChild(createElement(
                "h3", "workflow-agent-title", "Stock after dispatch"
            ));
            const wrapper = createElement("div", "agent-table-wrapper");
            const table = createElement("table", "agent-result-table");

            const headRow = document.createElement("tr");
            ["item", "warehouse", "before", "after", "unit"].forEach(label => {
                headRow.appendChild(createElement("th", "", label));
            });
            const thead = document.createElement("thead");
            thead.appendChild(headRow);
            table.appendChild(thead);

            const tbody = document.createElement("tbody");
            inventory
                .filter(row => Number(row.allocated_quantity) > 0)
                .forEach(row => {
                    const tr = document.createElement("tr");
                    [
                        row.item_name,
                        row.warehouse,
                        row.initial_quantity,
                        row.remaining_quantity,
                        row.unit
                    ].forEach(value => {
                        tr.appendChild(createElement("td", "", value ?? "—"));
                    });
                    tbody.appendChild(tr);
                });
            table.appendChild(tbody);
            wrapper.appendChild(table);
            outcome.appendChild(wrapper);
        });
                    renderDispatchPanel(supply, vehicle);

        resultsEl.appendChild(panel);
    }
        buttons.forEach(button => button.disabled = true);

        statusEl.textContent = `Running ${agentName}...`;
        statusEl.className = "agent-status-running";
        resultsEl.replaceChildren();

        try {
            const response = await fetch(endpoint, {
                method: "POST",
                headers: { "Content-Type": "application/json" }
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(
                    data.error || `HTTP ${response.status}`
                );
            }

            renderAgentData(data);

            statusEl.textContent = `${agentName} completed successfully.`;
            statusEl.className = "agent-status-success";

        } catch (error) {
            statusEl.textContent = `${agentName} failed: ${error.message}`;
            statusEl.className = "agent-status-error";

            resultsEl.appendChild(createElement(
                "p", "agent-error-message", error.message
            ));

        } finally {
            buttons.forEach(button => button.disabled = false);
        }
    }

    impactBtn?.addEventListener("click", () =>
        runAgent("/api/agents/impact-assessment", "Impact Assessment Agent")
    );

    supplyBtn?.addEventListener("click", () =>
        runAgent("/api/agents/supply-allocation", "Supply Management Agent")
    );

    vehicleBtn?.addEventListener("click", () =>
        runAgent("/api/agents/vehicle-assignment", "Vehicle Assignment Agent")
    );

    
    fullWorkflowBtn?.addEventListener("click", async () => {
        buttons.forEach(button => button.disabled = true);

        statusEl.textContent = "Running Full Emergency Response...";
        statusEl.className = "agent-status-running";
        resultsEl.replaceChildren();

        const workflow = [
            ["/api/agents/impact-assessment", "Impact Assessment"],
            ["/api/agents/supply-allocation", "Supply Allocation"],
            ["/api/agents/vehicle-assignment", "Vehicle Assignment"]
        ];

        try {
            const results = [];

            for (const [endpoint, name] of workflow) {
                statusEl.textContent = `Running ${name}...`;

                const response = await fetch(endpoint, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" }
                });

                const data = await response.json();

                if (!response.ok) {
                    throw new Error(data.error || `${name} failed`);
                }

                results.push({ name, data });
            }

                        const impact = results[0].data;
            const supply = results[1].data;
            const vehicle = results[2].data;

            const banner = createElement("div", "workflow-banner");
            const stats = [
                [impact.assessed_count, "Requests assessed"],
                [supply.summary?.fully_allocated_count, "Fully allocated"],
                [supply.summary?.partially_allocated_count, "Partially allocated"],
                [vehicle.summary?.assigned_count, "Vehicles assigned"],
                [vehicle.summary?.unassigned_count, "Unassigned"]
            ];

            stats.forEach(([value, label]) => {
                const stat = createElement("div", "workflow-stat");
                stat.appendChild(createElement("strong", "", value ?? 0));
                stat.appendChild(createElement("span", "", label));
                banner.appendChild(stat);
            });

            resultsEl.appendChild(banner);

            results.forEach(({ name, data }, index) => {
                resultsEl.appendChild(createElement(
                    "h3", "workflow-agent-title", `${index + 1}. ${name}`
                ));
                renderAgentData(data, true);
            });

            statusEl.textContent =
                "Full Emergency Response completed successfully.";
            statusEl.className = "agent-status-success";

        } catch (error) {
            statusEl.textContent = `Workflow failed: ${error.message}`;
            statusEl.className = "agent-status-error";

        } finally {
            buttons.forEach(button => button.disabled = false);
        }
    });

})();

// ---------------- INITIAL LOAD ----------------

async function initializeApp() {
    await checkBackend();
    await loadDashboard();
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeApp);
} else {
    initializeApp();
}
