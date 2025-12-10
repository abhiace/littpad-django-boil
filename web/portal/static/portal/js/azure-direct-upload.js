const AZURE_MODULE_URL = "https://esm.sh/@azure/storage-blob@12.18.0?bundle";

function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) {
        return parts.pop().split(';').shift();
    }
    return undefined;
}

function formatError(error) {
    if (!error) {
        return "Upload failed";
    }
    if (typeof error === "string") {
        return error;
    }
    if (error.message) {
        return error.message;
    }
    return String(error);
}

async function ensureAzureModule() {
    if (!window.__azureBlobModulePromise) {
        window.__azureBlobModulePromise = import(AZURE_MODULE_URL);
    }
    return window.__azureBlobModulePromise;
}

async function requestSas(root, file) {
    const endpoint = root.dataset.uploadEndpoint;
    if (!endpoint) {
        throw new Error("Upload endpoint is not configured.");
    }

    const payload = {
        file_name: file.name,
        content_type: file.type || "application/octet-stream",
        size: file.size,
        prefix: root.dataset.uploadPrefix || null,
    };

    const response = await fetch(endpoint, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": getCookie("csrftoken") || "",
        },
        body: JSON.stringify(payload),
    });

    if (!response.ok) {
        const text = await response.text();
        throw new Error(text || `Failed to obtain SAS URL (status ${response.status}).`);
    }

    return response.json();
}

function updateCurrentDisplay(root, { url, path }) {
    const link = root.querySelector('[data-role="current-link"]');
    const pathLabel = root.querySelector('[data-role="current-path"]');
    const emptyState = root.querySelector('[data-role="current-empty"]');

    if (link) {
        if (url) {
            link.href = url;
            link.textContent = "Current file";
            link.removeAttribute("hidden");
        } else {
            link.setAttribute("hidden", "hidden");
        }
    }

    if (pathLabel) {
        if (path) {
            pathLabel.textContent = path;
            pathLabel.removeAttribute("hidden");
        } else {
            pathLabel.textContent = "";
            pathLabel.setAttribute("hidden", "hidden");
        }
    }

    if (emptyState) {
        if (!url && !path) {
            emptyState.removeAttribute("hidden");
        } else {
            emptyState.setAttribute("hidden", "hidden");
        }
    }
}

function resetProgress(progressWrapper, progressBar, progressLabel) {
    if (progressWrapper) {
        progressWrapper.hidden = true;
    }
    if (progressBar) {
        progressBar.value = 0;
    }
    if (progressLabel) {
        progressLabel.textContent = "";
    }
}

function setProgress(progressWrapper, progressBar, progressLabel, value) {
    if (!progressWrapper || !progressBar || !progressLabel) {
        return;
    }
    progressWrapper.hidden = false;
    progressBar.value = value;
    progressLabel.textContent = `${value}%`;
}

function setStatus(statusEl, text, type = "info") {
    if (!statusEl) {
        return;
    }
    statusEl.textContent = text || "";
    statusEl.dataset.statusType = type;
}

async function uploadFile(root, file, elements) {
    const { hiddenInput, fileInput, progressWrapper, progressBar, progressLabel, statusEl } = elements;

    try {
        fileInput.disabled = true;
        setStatus(statusEl, "Requesting upload token...");
        setProgress(progressWrapper, progressBar, progressLabel, 0);

        const sasPayload = await requestSas(root, file);
        const azureModule = await ensureAzureModule();
        const BlockBlobClient = azureModule.BlockBlobClient || azureModule.default?.BlockBlobClient;
        if (!BlockBlobClient) {
            throw new Error("Failed to load Azure Blob client module.");
        }

        const client = new BlockBlobClient(sasPayload.upload_url || sasPayload.uploadUrl);
        if (!client) {
            throw new Error("Failed to initialise Azure client.");
        }

        setStatus(statusEl, "Uploading file...");

        await client.uploadBrowserData(file, {
            blobHTTPHeaders: {
                blobContentType: file.type || "application/octet-stream",
            },
            onProgress: (ev) => {
                if (!file.size) {
                    return;
                }
                const percent = Math.min(100, Math.round((ev.loadedBytes / file.size) * 100));
                setProgress(progressWrapper, progressBar, progressLabel, percent);
            },
        });

        hiddenInput.value = sasPayload.blob_path || sasPayload.blobPath || "";
        updateCurrentDisplay(root, {
            url: sasPayload.download_url || sasPayload.downloadUrl || "",
            path: hiddenInput.value,
        });

        setProgress(progressWrapper, progressBar, progressLabel, 100);
        setStatus(statusEl, "Upload complete", "success");
    } catch (error) {
        console.error(error);
        setStatus(statusEl, formatError(error), "error");
        resetProgress(progressWrapper, progressBar, progressLabel);
        fileInput.value = "";
    } finally {
        fileInput.disabled = false;
    }
}

export function initAzureDirectUpload(target) {
    const root = typeof target === "string" ? document.querySelector(target) : target;
    if (!root || root.dataset.initialised) {
        return;
    }

    root.dataset.initialised = "true";

    const hiddenInput = root.querySelector('[data-role="value-input"]');
    const fileInput = root.querySelector('[data-role="file-input"]');
    const clearButton = root.querySelector('[data-role="clear"]');
    const progressWrapper = root.querySelector('[data-role="progress-wrapper"]');
    const progressBar = root.querySelector('[data-role="progress-bar"]');
    const progressLabel = root.querySelector('[data-role="progress-label"]');
    const statusEl = root.querySelector('[data-role="status"]');

    if (!hiddenInput || !fileInput) {
        setStatus(statusEl, "Upload widget misconfigured.", "error");
        return;
    }

    fileInput.addEventListener("change", () => {
        const file = fileInput.files && fileInput.files[0];
        if (!file) {
            return;
        }
        uploadFile(root, file, { hiddenInput, fileInput, progressWrapper, progressBar, progressLabel, statusEl });
    });

    if (clearButton) {
        clearButton.addEventListener("click", () => {
            hiddenInput.value = "";
            if (fileInput) {
                fileInput.value = "";
            }
            updateCurrentDisplay(root, { url: "", path: "" });
            resetProgress(progressWrapper, progressBar, progressLabel);
            setStatus(statusEl, "", "info");
        });
    }

    // Ensure the current display reflects any pre-existing value
    updateCurrentDisplay(root, {
        url: root.dataset.currentUrl || "",
        path: hiddenInput.value || "",
    });
}
