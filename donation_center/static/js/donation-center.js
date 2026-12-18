// Find the page elements used by the JavaScript below.
var bloodCards = document.querySelectorAll(".inventory-item");
var homeDonorTable = document.getElementById("homeDonors");
var directoryDonorTable = document.getElementById("donorDirectory");
var requestRows = document.getElementById("requestRows");
var requestMessage = document.getElementById("requestMessage");
var donorForm = document.getElementById("donorForm");
var donorNameInput = document.getElementById("donorName");
var donorPhoneInput = document.getElementById("donorPhone");
var stockDialog = document.getElementById("stockDialog");
var bloodTypeInput = document.getElementById("stockBloodType");
var unitsInput = document.getElementById("stockUnits");

// Donor table helpers
function findBloodCard(bloodType) {
  for (var i = 0; i < bloodCards.length; i++) {
    if (bloodCards[i].getAttribute("data-blood-type") === bloodType) {
      return bloodCards[i];
    }
  }

  return null;
}

function addDonorRow(table, donor, includeId) {
  var emptyState = table.querySelector("[data-empty-state]");
  if (emptyState) {
    emptyState.remove();
  }

  var row = document.createElement("tr");

  if (includeId) {
    var idCell = document.createElement("td");
    idCell.textContent = donor.id;
    row.appendChild(idCell);
  }

  var nameCell = document.createElement("td");
  nameCell.textContent = donor.name;
  row.appendChild(nameCell);

  var phoneCell = document.createElement("td");
  phoneCell.textContent = donor.phone;
  row.appendChild(phoneCell);

  if (includeId) {
    var actionCell = document.createElement("td");
    var removeButton = document.createElement("button");
    removeButton.className = "btn btn-outline-danger btn-sm";
    removeButton.type = "button";
    removeButton.setAttribute("data-remove-donor", "");
    removeButton.textContent = "Remove";
    actionCell.appendChild(removeButton);
    row.appendChild(actionCell);
  }

  row.setAttribute("data-donor-id", donor.id);
  table.appendChild(row);
}

function showEmptyDonorTables() {
  if (homeDonorTable.querySelectorAll("tr").length === 0) {
    var homeEmptyRow = document.createElement("tr");
    var homeEmptyCell = document.createElement("td");
    homeEmptyCell.colSpan = 2;
    homeEmptyCell.textContent = "No donors registered yet.";
    homeEmptyRow.setAttribute("data-empty-state", "");
    homeEmptyRow.appendChild(homeEmptyCell);
    homeDonorTable.appendChild(homeEmptyRow);
  }

  if (directoryDonorTable.querySelectorAll("tr").length === 0) {
    var directoryEmptyRow = document.createElement("tr");
    var directoryEmptyCell = document.createElement("td");
    directoryEmptyCell.colSpan = 4;
    directoryEmptyCell.textContent = "No donors registered yet.";
    directoryEmptyRow.setAttribute("data-empty-state", "");
    directoryEmptyRow.appendChild(directoryEmptyCell);
    directoryDonorTable.appendChild(directoryEmptyRow);
  }
}

function loadSavedDonors() {
  fetch("/api/donation-center/donors")
    .then(function (response) {
      return response.json().then(function (body) {
        if (!response.ok) throw new Error(body.message || "Could not load donors.");
        return body;
      });
    })
    .then(function (body) {
      var donors = body.donors || [];
      homeDonorTable.innerHTML = "";
      directoryDonorTable.innerHTML = "";
      for (var i = 0; i < donors.length; i++) {
        var donor = {
          id: donors[i].donor_id,
          name: donors[i].donor_name,
          phone: donors[i].phone || "Not set"
        };
        addDonorRow(homeDonorTable, donor, false);
        addDonorRow(directoryDonorTable, donor, true);
      }
      showEmptyDonorTables();
      updateSummary();
    })
    .catch(function (error) {
      console.error("Could not load saved donors.", error);
      showMessage("Could not load saved donors.", true);
    });
}

// Update stock totals and the low-stock messages.
function updateSummary() {
  var donorCount = homeDonorTable.querySelectorAll("tr:not([data-empty-state])").length;
  document.getElementById("donorCount").textContent = donorCount;
  document.getElementById("donorPageCount").textContent = donorCount;

  if (window.bankStockState !== "loaded") {
    var inventoryState = window.bankStockState === "failed" ? "Unavailable" : "Loading…";
    document.getElementById("totalUnits").textContent = inventoryState;
    document.getElementById("inventoryTotal").textContent = inventoryState;
    document.getElementById("lowStockSummary").textContent = inventoryState;
    document.getElementById("inventoryLow").textContent = inventoryState;
    return;
  }

  var totalUnits = 0;
  var lowestType = "";
  var lowestAmount = null;

  for (var i = 0; i < bloodCards.length; i++) {
    var card = bloodCards[i];
    var units = Number(card.querySelector("[data-units]").textContent);
    var warning = card.querySelector(".fa-triangle-exclamation");

    totalUnits = totalUnits + units;

    if (units <= 50) {
      card.classList.add("low-stock");
      warning.hidden = false;

      if (lowestAmount === null || units < lowestAmount) {
        lowestAmount = units;
        lowestType = card.getAttribute("data-blood-type");
      }
    } else {
      card.classList.remove("low-stock");
      warning.hidden = true;
    }

    var inventoryRow = document.querySelector(
      '.inventory-row[data-blood-type="' + card.getAttribute("data-blood-type") + '"]'
    );
    if (inventoryRow) {
      inventoryRow.querySelector("[data-units]").textContent = units;
      var status = inventoryRow.querySelector("[data-status]");

      if (units <= 50) {
        status.className = "badge bg-danger";
        status.textContent = "Low stock";
      } else {
        status.className = "badge bg-success";
        status.textContent = "Available";
      }
    }
  }

  document.getElementById("totalUnits").textContent = totalUnits;
  document.getElementById("inventoryTotal").textContent = totalUnits;

  if (lowestType === "") {
    document.getElementById("lowStockSummary").textContent = "No low stock";
    document.getElementById("inventoryLow").textContent = "No low stock";
  } else {
    var lowestStock = lowestType + " (" + lowestAmount + " units)";
    document.getElementById("lowStockSummary").textContent = lowestStock;
    document.getElementById("inventoryLow").textContent = lowestStock;
  }
}

// Build and display the hospital requests table.
function renderRequests(requests) {
  requestRows.textContent = "";
  var pendingCount = 0;

  for (var i = 0; i < requests.length; i++) {
    var request = requests[i];
    var row = document.createElement("tr");
    var hospitalCell = document.createElement("td");
    hospitalCell.className = "request-hospital-cell";
    var hospitalName = document.createElement("strong");
    hospitalName.textContent = request.hospitalName;
    hospitalCell.appendChild(hospitalName);

    if (request.notes) {
      var notes = document.createElement("small");
      notes.className = "request-note";
      notes.textContent = request.notes;
      hospitalCell.appendChild(notes);
    }

    row.appendChild(hospitalCell);
    appendRequestCell(row, request.contactPhone || "Not provided");

    var bloodTypeCell = document.createElement("td");
    var bloodType = document.createElement("span");
    bloodType.className = "request-blood-type";
    bloodType.textContent = request.bloodType;
    bloodTypeCell.appendChild(bloodType);
    row.appendChild(bloodTypeCell);

    var unitsCell = document.createElement("td");
    unitsCell.className = "request-units";
    unitsCell.textContent = request.units;
    row.appendChild(unitsCell);

    var urgencyCell = document.createElement("td");
    var urgency = document.createElement("span");
    urgency.className = "request-urgency request-urgency-" + request.urgency;
    urgency.textContent = request.urgency;
    urgencyCell.appendChild(urgency);
    row.appendChild(urgencyCell);

    appendRequestCell(row, formatRequestDate(request.createdAt));

    var statusCell = document.createElement("td");
    var status = document.createElement("span");
    status.className = "request-status-badge status-" + request.status;
    status.textContent = request.status;
    statusCell.appendChild(status);
    row.appendChild(statusCell);

    var actionCell = document.createElement("td");
    if (request.status === "pending" || request.status === "Pending") {
      pendingCount++;
      actionCell.appendChild(createRequestAction("Accept", "Approved", request.id));
      actionCell.appendChild(createRequestAction("Cancel", "Cancelled", request.id));
    } else {
      actionCell.textContent = "-";
    }
    row.appendChild(actionCell);
    requestRows.appendChild(row);
  }

  if (requests.length === 0) {
    var emptyRow = document.createElement("tr");
    var emptyCell = document.createElement("td");
    emptyCell.colSpan = 8;
    emptyCell.className = "request-empty-cell";
    var emptyState = document.createElement("div");
    emptyState.className = "request-empty-state";
    var emptyIcon = document.createElement("i");
    emptyIcon.className = "fa-solid fa-inbox";
    emptyIcon.setAttribute("aria-hidden", "true");
    var emptyText = document.createElement("span");
    emptyText.textContent = "No hospital requests yet.";
    emptyState.appendChild(emptyIcon);
    emptyState.appendChild(emptyText);
    emptyCell.appendChild(emptyState);
    emptyRow.appendChild(emptyCell);
    requestRows.appendChild(emptyRow);
  }

  document.getElementById("pendingRequestCount").textContent = pendingCount;
  document.getElementById("allRequestCount").textContent = requests.length;
  document.getElementById("requestCountBadge").textContent = pendingCount;
}

function formatRequestDate(value) {
  var date = new Date(value);
  return isNaN(date.getTime()) ? "-" : date.toLocaleString();
}

// Create the cells and action buttons used in request rows.
function appendRequestCell(row, value) {
  var cell = document.createElement("td");
  cell.textContent = value;
  row.appendChild(cell);
}

function createRequestAction(label, status, requestId) {
  var button = document.createElement("button");
  button.className = status === "Approved"
    ? "btn btn-success btn-sm me-1"
    : "btn btn-outline-danger btn-sm";
  button.type = "button";
  button.setAttribute("data-request-action", status);
  button.setAttribute("data-request-id", requestId);
  button.textContent = label;
  return button;
}

function loadRequests() {
  fetch("/api/donation-center/requests")
    .then(function (response) {
      return response.json().then(function (body) {
        if (!response.ok) throw new Error(body.message || "Could not load requests.");
        return body;
      });
    })
    .then(function (body) {
      var requests = (body.requests || []).map(function (request) {
        var status = {
          Pending: "pending",
          Approved: "accepted",
          Fulfilled: "completed",
          Cancelled: "rejected"
        }[request.status] || "unknown";
        return {
          id: String(request.request_id),
          hospitalName: request.hospital_name,
          contactPhone: request.contact_phone || "",
          bloodType: request.type_name,
          units: request.quantity,
          urgency: request.urgency || "routine",
          notes: request.notes || "",
          status: status,
          createdAt: request.request_date
        };
      });
      renderRequests(requests);
      requestMessage.textContent = "";
      requestMessage.className = "request-message";
    })
    .catch(function (error) {
      console.error("Could not load hospital requests.", error);
      requestMessage.textContent = error.message;
      requestMessage.className = "request-message text-danger";
    });
}

// Show a short success or error message.
function showMessage(text, isError) {
  var message = document.getElementById("toast");
  message.textContent = text;

  if (isError) {
    message.className = "toast-message alert alert-danger shadow show";
  } else {
    message.className = "toast-message alert alert-success shadow show";
  }

  setTimeout(function () {
    message.classList.remove("show");
  }, 2200);
}

// Load saved information when the page opens.
loadSavedDonors();
showEmptyDonorTables();
updateSummary();

document.getElementById("profileButton").onclick = function () {
  document.getElementById("profile-tab").click();
};

document.getElementById("viewAllDonors").onclick = function () {
  document.getElementById("donors-tab").click();
};

document.getElementById("heroManageDonors").onclick = function () {
  document.getElementById("donors-tab").click();
};

document.getElementById("heroViewInventory").onclick = function () {
  document.getElementById("inventory-tab").click();
};

// Remove a donor when its Remove button is clicked.
directoryDonorTable.addEventListener("click", function (event) {
  var removeButton = event.target.closest("[data-remove-donor]");
  if (!removeButton) {
    return;
  }

  if (!window.confirm("Remove this donor?")) {
    return;
  }

  var row = removeButton.closest("tr");
  var donorId = row.getAttribute("data-donor-id");
  removeButton.disabled = true;

  fetch("/api/donation-center/donors/" + encodeURIComponent(donorId), { method: "DELETE" })
    .then(function (response) {
      return response.json().then(function (body) {
        if (!response.ok) throw new Error(body.message || "Could not remove donor.");
        return body;
      });
    })
    .then(function () {
      loadSavedDonors();
      showMessage("Donor removed.", false);
    })
    .catch(function (error) {
      console.error("Could not remove donor.", error);
      removeButton.disabled = false;
      showMessage(error.message, true);
    });
});

// Refresh the requests list and handle Accept or Decline.
document.getElementById("refreshRequests").onclick = loadRequests;

requestRows.addEventListener("click", function (event) {
  var actionButton = event.target.closest("[data-request-action]");
  if (!actionButton) {
    return;
  }

  var requestId = actionButton.getAttribute("data-request-id");
  var status = actionButton.getAttribute("data-request-action");
  actionButton.disabled = true;

  fetch("/api/donation-center/requests/" + encodeURIComponent(requestId) + "/" +
    (status === "Approved" ? "approve" : "cancel"), {
    method: "POST"
  })
    .then(function (response) {
      return response.json().then(function (body) {
        if (!response.ok) {
          throw new Error(body.message || "Could not update the request.");
        }
        return body;
      });
    })
    .then(function () {
      loadRequests();
      if (status === "Approved") {
        window.refreshBankStock();
      }
      showMessage(status === "Approved" ? "Request approved." : "Request cancelled.", false);
    })
    .catch(function (error) {
      actionButton.disabled = false;
      requestMessage.textContent = error.message;
      requestMessage.className = "request-message text-danger";
    });
});

donorForm.onsubmit = function (event) {
  event.preventDefault();

  var donorName = donorNameInput.value.trim();
  var donorPhone = donorPhoneInput.value.trim();

  if (donorName === "") {
    donorNameInput.reportValidity();
    return;
  }

  fetch("/api/donation-center/donors", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: donorName,
      phone: donorPhone
    })
  })
    .then(function (response) {
      return response.json().then(function (body) {
        if (!response.ok) throw new Error(body.message || "Could not save donor.");
        return body;
      });
    })
    .then(function () {
      loadSavedDonors();
      donorForm.reset();
      showMessage("Donor added.", false);
    })
    .catch(function (error) {
      console.error("Could not save donor.", error);
      showMessage(error.message, true);
    });
};

// Open, close, and save changes from the stock dialog.
document.getElementById("openStockDialog").onclick = function () {
  var selectedCard = findBloodCard(bloodTypeInput.value);
  unitsInput.value = selectedCard.querySelector("[data-units]").textContent;
  stockDialog.showModal();
};

document.getElementById("closeStockDialog").onclick = function () {
  stockDialog.close();
};

document.getElementById("stockForm").onsubmit = function (event) {
  event.preventDefault();

  if (!unitsInput.reportValidity()) {
    return;
  }

  var selectedCard = findBloodCard(bloodTypeInput.value);
  fetch("/api/donation-center/stock", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      bloodType: bloodTypeInput.value,
      quantity: unitsInput.value
    })
  })
    .then(function (response) {
      return response.json().then(function (body) {
        if (!response.ok) throw new Error(body.message || "Could not save stock.");
        return body;
      });
    })
    .then(function () {
      selectedCard.querySelector("[data-units]").textContent = unitsInput.value;
      updateSummary();
      stockDialog.close();
      showMessage("Blood stock updated.", false);
    })
    .catch(function (error) {
      console.error("Could not save blood stock.", error);
      showMessage(error.message, true);
    });
};

loadRequests();
