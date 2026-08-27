/**
 * CIVIL BRIDGE DRAWING EXTRACTOR - INTERACTIVE APP ENGINE
 * EXCEL-LIKE SPREADSHEET VISUALIZATION & DAY/NIGHT THEMES
 */

const STATE = {
    session: null,
    currentPageIndex: 0,
    currentMode: 'existing',
    theme: 'dark', // 'dark' or 'light'
    activeTool: 'draw', // 'draw' or 'pan'
    overlaysVisible: true,
    zoom: 1.0,
    pan: { x: 0, y: 0 },
    isPanning: false,
    isDrawing: false,
    isResizing: false,
    isMovingBox: false,
    activeHandle: null,
    resizeStart: null,
    moveStart: null,
    isSpacePressed: false,
    dragStart: { x: 0, y: 0 },
    selectedSection: null, // { box_2d: [ymin, xmin, ymax, xmax], title: string, id: string, isCustom: boolean, element: HTMLElement }
    selectedSectionIds: new Set(), // Set of selected section IDs for multi-selection
    extractedSectionsByMode: {
        existing: new Map(),
        proposed: new Map(),
        depreciating: new Map()
    },
    get extractedSections() {
        if (!this.extractedSectionsByMode[this.currentMode]) {
            this.extractedSectionsByMode[this.currentMode] = new Map();
        }
        return this.extractedSectionsByMode[this.currentMode];
    },
    currentValuesList: [], // cached current active extracted values list
    activeCellCoord: 'A1'
};

// Solid Black Palette for Detected Bounding Boxes
const PALETTE = ['#000000'];

// DOM Elements
const elements = {
    themeToggleBtn: document.getElementById('themeToggleBtn'),
    themeLabel: document.getElementById('themeLabel'),
    pdfFileInput: document.getElementById('pdfFileInput'),
    uploadBtn: document.getElementById('uploadBtn'),
    emptyState: document.getElementById('emptyState'),
    drawingContainer: document.getElementById('drawingContainer'),
    drawingImage: document.getElementById('drawingImage'),
    boundingOverlay: document.getElementById('boundingOverlay'),
    canvasViewport: document.getElementById('canvasViewport'),
    panToolBtn: document.getElementById('panToolBtn'),
    drawBoxToolBtn: document.getElementById('drawBoxToolBtn'),
    toggleDetectedBoxesBtn: document.getElementById('toggleDetectedBoxesBtn'),
    pageControls: document.getElementById('pageControls'),
    pageIndicator: document.getElementById('pageIndicator'),
    prevPageBtn: document.getElementById('prevPageBtn'),
    nextPageBtn: document.getElementById('nextPageBtn'),
    zoomInBtn: document.getElementById('zoomInBtn'),
    zoomOutBtn: document.getElementById('zoomOutBtn'),
    zoomResetBtn: document.getElementById('zoomResetBtn'),
    zoomLevelText: document.getElementById('zoomLevelText'),
    floatingActionBar: document.getElementById('floatingActionBar'),
    selectedSectionTitle: document.getElementById('selectedSectionTitle'),
    selectedSectionCoords: document.getElementById('selectedSectionCoords'),
    extractSelectionBtn: document.getElementById('extractSelectionBtn'),
    extractSpinner: document.getElementById('extractSpinner'),
    extractBtnText: document.getElementById('extractBtnText'),
    clearSelectionBtn: document.getElementById('clearSelectionBtn'),
    sectionsList: document.getElementById('sectionsList'),
    sectionCountBadge: document.getElementById('sectionCountBadge'),
    extractAllSectionsBtn: document.getElementById('extractAllSectionsBtn'),

    // Multi-Selection Controls
    selectAllSectionsCheckbox: document.getElementById('selectAllSectionsCheckbox'),
    selectAllText: document.getElementById('selectAllText'),
    extractSelectedBtn: document.getElementById('extractSelectedBtn'),
    selectedCountBadge: document.getElementById('selectedCountBadge'),

    // Excel Spreadsheet Components
    currentJsonTitle: document.getElementById('currentJsonTitle'),
    jsonStatusChip: document.getElementById('jsonStatusChip'),
    excelExtractAllBtn: document.getElementById('excelExtractAllBtn'),
    exportCsvBtn: document.getElementById('exportCsvBtn'),
    copyJsonBtn: document.getElementById('copyJsonBtn'),
    toggleRawJsonBtn: document.getElementById('toggleRawJsonBtn'),
    exportMergedBtn: document.getElementById('exportMergedBtn'),
    excelNameBox: document.getElementById('excelNameBox'),
    excelFormulaInput: document.getElementById('excelFormulaInput'),
    excelGridTable: document.getElementById('excelGridTable'),
    excelGridBody: document.getElementById('excelGridBody'),
    excelSheetTabName: document.getElementById('excelSheetTabName'),
    excelRowCount: document.getElementById('excelRowCount'),
    excelActiveMode: document.getElementById('excelActiveMode'),
    rawJsonPanel: document.getElementById('rawJsonPanel'),
    closeRawJsonBtn: document.getElementById('closeRawJsonBtn'),
    jsonCodeOutput: document.getElementById('jsonCodeOutput'),

    // Metadata & Modals
    loadingModal: document.getElementById('loadingModal'),
    loadingTitle: document.getElementById('loadingTitle'),
    loadingMessage: document.getElementById('loadingMessage'),
    toastContainer: document.getElementById('toastContainer'),
    metaBridgeNo: document.getElementById('metaBridgeNo'),
    metaRdsoNo: document.getElementById('metaRdsoNo'),
    metaBridgeType: document.getElementById('metaBridgeType'),
    metaCellsSpan: document.getElementById('metaCellsSpan'),
    metaSpanSize: document.getElementById('metaSpanSize'),
    metaBoxHeight: document.getElementById('metaBoxHeight'),
    metaColor: document.getElementById('metaColor'),
};

// ==============================================================================
// INITIALIZATION & EVENT LISTENERS
// ==============================================================================

document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    setupModeSelectors();
    setupToolbar();
    setupTabs();
    setupCanvasInteractions();
    setupUploadHandlers();
    setupExportHandlers();
    setupExcelInteractions();

    window.addEventListener('resize', () => {
        if (STATE.session) fitDrawingToScreen();
    });
});

// ==============================================================================
// DAY / NIGHT THEME ENGINE
// ==============================================================================

function initTheme() {
    const savedTheme = localStorage.getItem('bridge-extractor-theme') || 'dark';
    setTheme(savedTheme);

    elements.themeToggleBtn.addEventListener('click', () => {
        const nextTheme = STATE.theme === 'dark' ? 'light' : 'dark';
        setTheme(nextTheme);
        showToast(`Switched to ${nextTheme === 'dark' ? '🌙 Night' : '☀️ Day'} Mode`);
    });
}

function setTheme(theme) {
    STATE.theme = theme;
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('bridge-extractor-theme', theme);
    if (elements.themeLabel) {
        elements.themeLabel.textContent = theme === 'dark' ? 'Night' : 'Day';
    }
}

// ==============================================================================
// MODE SELECTOR & TABS
// ==============================================================================

function setupModeSelectors() {
    document.querySelectorAll('.mode-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.mode-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            STATE.currentMode = btn.dataset.mode;
            elements.metaColor.textContent = STATE.currentMode === 'existing' ? 'grey' : STATE.currentMode === 'proposed' ? 'red' : 'green';
            if (elements.excelActiveMode) {
                elements.excelActiveMode.textContent = `Mode: ${STATE.currentMode.charAt(0).toUpperCase() + STATE.currentMode.slice(1)}`;
            }

            // Update sidebar section status badges for the newly selected mode
            if (STATE.session && STATE.session.pages && STATE.session.pages[STATE.currentPageIndex]) {
                const allSecs = getAllCurrentPageSections();
                allSecs.forEach(sec => {
                    const isExtracted = STATE.extractedSections.has(sec.id);
                    updateSectionStatus(sec.id, isExtracted ? 'extracted' : 'pending');
                });
            }

            // Re-render the Excel grid for the newly selected mode
            renderConsolidatedExcelSheet(STATE.selectedSection?.id);

            showToast(`Mode switched to: ${btn.innerText.trim()}`);
        });
    });
}

function setupTabs() {
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
            btn.classList.add('active');
            const target = document.getElementById(btn.dataset.tab);
            if (target) target.classList.add('active');
        });
    });
}

function setupToolbar() {
    elements.panToolBtn.addEventListener('click', () => setTool('pan'));
    elements.drawBoxToolBtn.addEventListener('click', () => setTool('draw'));

    elements.toggleDetectedBoxesBtn.addEventListener('click', () => {
        STATE.overlaysVisible = !STATE.overlaysVisible;
        elements.toggleDetectedBoxesBtn.classList.toggle('active', STATE.overlaysVisible);
        elements.boundingOverlay.style.display = STATE.overlaysVisible ? 'block' : 'none';
        showToast(STATE.overlaysVisible ? 'Section overlays visible' : 'Section overlays hidden');
    });

    elements.prevPageBtn.addEventListener('click', () => switchPage(STATE.currentPageIndex - 1));
    elements.nextPageBtn.addEventListener('click', () => switchPage(STATE.currentPageIndex + 1));

    elements.zoomInBtn.addEventListener('click', () => setZoom(STATE.zoom * 1.25));
    elements.zoomOutBtn.addEventListener('click', () => setZoom(STATE.zoom / 1.25));
    elements.zoomResetBtn.addEventListener('click', fitDrawingToScreen);

    elements.clearSelectionBtn.addEventListener('click', clearSelection);
    elements.extractSelectionBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        if (STATE.selectedSectionIds.size > 1) {
            extractSelectedSections();
        } else {
            extractCurrentSelection();
        }
    });

    if (elements.extractAllSectionsBtn) {
        elements.extractAllSectionsBtn.addEventListener('click', extractAllSectionsDirectly);
    }
    if (elements.excelExtractAllBtn) {
        elements.excelExtractAllBtn.addEventListener('click', extractAllSectionsDirectly);
    }

    // Multi-Selection Controls
    if (elements.selectAllSectionsCheckbox) {
        elements.selectAllSectionsCheckbox.addEventListener('change', (e) => {
            const allSecs = getAllCurrentPageSections();
            if (e.target.checked) {
                allSecs.forEach(s => STATE.selectedSectionIds.add(s.id));
                if (!STATE.selectedSection && allSecs.length > 0) {
                    STATE.selectedSection = { ...allSecs[0], element: document.querySelector(`.bbox-element[data-section-id="${allSecs[0].id}"]`) };
                }
            } else {
                STATE.selectedSectionIds.clear();
                clearSelection();
            }
            updateMultiSelectionUI();
            updateCanvasHighlights();
        });
    }

    if (elements.extractSelectedBtn) {
        elements.extractSelectedBtn.addEventListener('click', () => {
            extractSelectedSections();
        });
    }

    // Prevent clicks inside floating action bar from propagating to canvas
    elements.floatingActionBar.addEventListener('mousedown', (e) => e.stopPropagation());
    elements.floatingActionBar.addEventListener('click', (e) => e.stopPropagation());
}

function setTool(tool) {
    STATE.activeTool = tool;
    elements.panToolBtn.classList.toggle('active', tool === 'pan');
    elements.drawBoxToolBtn.classList.toggle('active', tool === 'draw');
    updateViewportCursor();
}

function updateViewportCursor() {
    if (STATE.isPanning || STATE.isSpacePressed || STATE.activeTool === 'pan') {
        elements.canvasViewport.className = 'canvas-viewport panning';
    } else {
        elements.canvasViewport.className = 'canvas-viewport drawing';
    }
}

// ==============================================================================
// DOCUMENT UPLOAD & PREPARATION (PDF & IMAGE SUPPORT)
// ==============================================================================

function setupUploadHandlers() {
    elements.uploadBtn.addEventListener('click', () => elements.pdfFileInput.click());

    elements.pdfFileInput.addEventListener('change', async (e) => {
        const file = e.target.files[0];
        if (!file) return;
        await uploadAndPrepareDocument(file);
    });

    elements.canvasViewport.addEventListener('dragover', (e) => {
        e.preventDefault();
        e.dataTransfer.dropEffect = 'copy';
    });

    elements.canvasViewport.addEventListener('drop', async (e) => {
        e.preventDefault();
        const files = e.dataTransfer.files;
        if (files.length > 0) {
            const f = files[0];
            const isPdf = f.type === 'application/pdf' || f.name.toLowerCase().endsWith('.pdf');
            const isImg = f.type.startsWith('image/') || /\.(png|jpe?g|webp|bmp|tiff?)$/i.test(f.name);
            if (isPdf || isImg) {
                await uploadAndPrepareDocument(f);
            } else {
                showToast('Please drop a PDF or Image drawing file.', 'error');
            }
        }
    });
}

async function uploadAndPrepareDocument(file) {
    showLoading('Analyzing Drawing & Preparing Workspace', 'Rendering high-resolution drawing & detecting section components with AI Vision...');

    const formData = new FormData();
    formData.append('file', file);
    formData.append('mode', STATE.currentMode);

    try {
        const response = await fetch('/api/document/prepare', {
            method: 'POST',
            body: formData
        });

        if (!response.ok) {
            const err = await response.json();
            throw new Error(err.detail || 'Failed to prepare document.');
        }

        const data = await response.json();
        STATE.session = data;
        STATE.currentPageIndex = 0;
        STATE.selectedSectionIds.clear();
        STATE.selectedSection = null;
        STATE.extractedSectionsByMode = {
            existing: new Map(),
            proposed: new Map(),
            depreciating: new Map()
        };

        // Ensure custom_sections array exists on each page
        if (STATE.session.pages) {
            STATE.session.pages.forEach(p => {
                if (!p.custom_sections) p.custom_sections = [];
            });
        }

        hideLoading();
        showToast('Drawing loaded & candidate sections ready!', 'success');
        renderCurrentPage();

    } catch (err) {
        hideLoading();
        showToast(`Error: ${err.message}`, 'error');
    }
}

// ==============================================================================
// SECTION ACCESS HELPERS
// ==============================================================================

function getAllCurrentPageSections() {
    if (!STATE.session || !STATE.session.pages || !STATE.session.pages[STATE.currentPageIndex]) {
        return [];
    }
    const page = STATE.session.pages[STATE.currentPageIndex];
    const detected = page.detected_sections || [];
    const custom = page.custom_sections || [];
    return [...detected, ...custom];
}

function findSectionById(secId) {
    const all = getAllCurrentPageSections();
    return all.find(s => s.id === secId) || null;
}

// ==============================================================================
// CANVAS RENDERING & PAGE SWITCHING
// ==============================================================================

function renderCurrentPage() {
    if (!STATE.session || !STATE.session.pages || STATE.session.pages.length === 0) return;

    const page = STATE.session.pages[STATE.currentPageIndex];
    if (!page.custom_sections) page.custom_sections = [];

    elements.emptyState.style.display = 'none';
    elements.drawingContainer.style.display = 'block';
    elements.boundingOverlay.style.display = 'block';
    STATE.overlaysVisible = true;
    elements.toggleDetectedBoxesBtn.classList.add('active');

    if (STATE.session.total_pages > 1) {
        elements.pageControls.style.display = 'flex';
        elements.pageIndicator.textContent = `Page ${page.page_number} / ${STATE.session.total_pages}`;
        elements.prevPageBtn.disabled = STATE.currentPageIndex === 0;
        elements.nextPageBtn.disabled = STATE.currentPageIndex === STATE.session.total_pages - 1;
    } else {
        elements.pageControls.style.display = 'none';
    }

    const onImageLoaded = () => {
        fitDrawingToScreen();
        renderAllBoundingBoxes();
        populateSidebarSections();
        populateMetadata(page.metadata);
        updateMultiSelectionUI();
    };

    elements.drawingImage.onload = onImageLoaded;
    elements.drawingImage.src = page.clean_image_url;
    if (elements.drawingImage.complete && elements.drawingImage.naturalWidth > 0) {
        onImageLoaded();
    }
}

function switchPage(newIndex) {
    if (!STATE.session || newIndex < 0 || newIndex >= STATE.session.pages.length) return;
    STATE.currentPageIndex = newIndex;
    clearSelection();
    renderCurrentPage();
}

function fitDrawingToScreen() {
    if (!elements.drawingImage.naturalWidth) return;
    const viewportRect = elements.canvasViewport.getBoundingClientRect();
    const imgW = elements.drawingImage.naturalWidth;
    const imgH = elements.drawingImage.naturalHeight;

    const pad = 40;
    const availW = Math.max(100, viewportRect.width - pad);
    const availH = Math.max(100, viewportRect.height - pad);

    const scaleX = availW / imgW;
    const scaleY = availH / imgH;
    const fitZoom = Math.min(scaleX, scaleY, 1.0);

    STATE.zoom = Math.max(fitZoom, 0.05);
    STATE.pan.x = Math.round((viewportRect.width - imgW * STATE.zoom) / 2);
    STATE.pan.y = Math.round((viewportRect.height - imgH * STATE.zoom) / 2);
    applyTransform();
}

function setZoom(newZoom, originX = null, originY = null) {
    if (!elements.drawingImage.naturalWidth) return;
    const viewportRect = elements.canvasViewport.getBoundingClientRect();
    const clampedZoom = Math.max(0.05, Math.min(6.0, newZoom));

    const focusX = originX !== null ? originX : (viewportRect.width / 2);
    const focusY = originY !== null ? originY : (viewportRect.height / 2);

    STATE.pan.x = Math.round(focusX - (focusX - STATE.pan.x) * (clampedZoom / STATE.zoom));
    STATE.pan.y = Math.round(focusY - (focusY - STATE.pan.y) * (clampedZoom / STATE.zoom));
    STATE.zoom = clampedZoom;

    applyTransform();
}

function applyTransform() {
    elements.drawingContainer.style.transform = `translate(${STATE.pan.x}px, ${STATE.pan.y}px) scale(${STATE.zoom})`;
    elements.zoomLevelText.textContent = `${Math.round(STATE.zoom * 100)}%`;

    if (STATE.selectedSection && STATE.selectedSection.element) {
        updateHandleSizes(STATE.selectedSection.element);
    }
}

// ==============================================================================
// BOUNDING BOX OVERLAYS & RESIZING ENGINE
// ==============================================================================

function renderAllBoundingBoxes() {
    elements.boundingOverlay.innerHTML = '';
    const allSections = getAllCurrentPageSections();
    if (!allSections || allSections.length === 0) return;

    const imgW = elements.drawingImage.naturalWidth || 1000;
    const imgH = elements.drawingImage.naturalHeight || 1000;

    allSections.forEach((sec, idx) => {
        const [ymin, xmin, ymax, xmax] = sec.box_2d;
        const isCustom = !!sec.isCustom;
        const isSelected = STATE.selectedSection && STATE.selectedSection.id === sec.id;
        const isMultiSelected = STATE.selectedSectionIds.has(sec.id);

        const x0 = (xmin * imgW) / 1000;
        const y0 = (ymin * imgH) / 1000;
        const w = ((xmax - xmin) * imgW) / 1000;
        const h = ((ymax - ymin) * imgH) / 1000;

        const boxEl = document.createElement('div');
        boxEl.className = 'bbox-element';
        if (isCustom) boxEl.classList.add('custom-box');
        if (isSelected) boxEl.classList.add('selected');
        else if (isMultiSelected) boxEl.classList.add('multi-selected');

        boxEl.dataset.sectionId = sec.id;
        boxEl.style.left = `${x0}px`;
        boxEl.style.top = `${y0}px`;
        boxEl.style.width = `${w}px`;
        boxEl.style.height = `${h}px`;

        const badge = document.createElement('div');
        badge.className = `bbox-badge ${isCustom ? 'custom-badge' : ''}`;
        const prefix = isCustom ? `[${sec.index || 'C'}] ` : `[${sec.index}] `;
        badge.textContent = `${prefix}${sec.title}`;
        boxEl.appendChild(badge);

        if (isSelected) {
            attachResizeHandles(boxEl);
            STATE.selectedSection.element = boxEl;
        }

        boxEl.addEventListener('mousedown', (e) => {
            if (e.button !== 0) return;
            if (e.target.closest('.bbox-edge-zone') || e.target.closest('.bbox-corner-zone')) return;

            e.stopPropagation();

            if (e.shiftKey || e.ctrlKey) {
                // Multi-select toggle
                toggleSectionSelection(sec.id);
            } else {
                selectSection(sec, boxEl);

                // Start Move Box
                STATE.isMovingBox = true;
                STATE.moveStart = {
                    mouseX: e.clientX,
                    mouseY: e.clientY,
                    boxLeft: parseFloat(boxEl.style.left) || 0,
                    boxTop: parseFloat(boxEl.style.top) || 0,
                    boxWidth: parseFloat(boxEl.style.width) || 0,
                    boxHeight: parseFloat(boxEl.style.height) || 0,
                    element: boxEl
                };
            }
        });

        elements.boundingOverlay.appendChild(boxEl);
    });
}

function selectSection(sec, boxElement) {
    removeAllResizeHandles();

    elements.boundingOverlay.style.display = 'block';
    STATE.overlaysVisible = true;
    elements.toggleDetectedBoxesBtn.classList.add('active');

    if (!boxElement && sec && sec.id) {
        boxElement = document.querySelector(`.bbox-element[data-section-id="${sec.id}"]`);
    }

    document.querySelectorAll('.bbox-element').forEach(el => {
        el.classList.remove('selected');
        el.classList.remove('multi-selected');
    });

    const imgW = elements.drawingImage.naturalWidth || 1000;
    const imgH = elements.drawingImage.naturalHeight || 1000;
    const [ymin, xmin, ymax, xmax] = sec.box_2d;

    if (!boxElement) {
        boxElement = document.createElement('div');
        boxElement.className = `bbox-element selected ${sec.isCustom ? 'custom-box' : ''}`;
        if (sec.id) boxElement.dataset.sectionId = sec.id;
        boxElement.style.left = `${(xmin * imgW) / 1000}px`;
        boxElement.style.top = `${(ymin * imgH) / 1000}px`;
        boxElement.style.width = `${((xmax - xmin) * imgW) / 1000}px`;
        boxElement.style.height = `${((ymax - ymin) * imgH) / 1000}px`;
        elements.boundingOverlay.appendChild(boxElement);
    } else {
        boxElement.style.left = `${(xmin * imgW) / 1000}px`;
        boxElement.style.top = `${(ymin * imgH) / 1000}px`;
        boxElement.style.width = `${((xmax - xmin) * imgW) / 1000}px`;
        boxElement.style.height = `${((ymax - ymin) * imgH) / 1000}px`;
        boxElement.classList.add('selected');
    }

    attachResizeHandles(boxElement);

    STATE.selectedSection = {
        box_2d: [...sec.box_2d],
        title: sec.title,
        id: sec.id,
        isCustom: !!sec.isCustom,
        element: boxElement
    };

    // Update multi-selection set to reflect this single selection
    STATE.selectedSectionIds.clear();
    STATE.selectedSectionIds.add(sec.id);

    highlightSidebarSection(sec.id);
    updateSelectionUI();
    updateMultiSelectionUI();

    // If this section was already extracted, display its data immediately in Excel Sheet
    if (STATE.extractedSections.has(sec.id)) {
        renderConsolidatedExcelSheet(sec.id);
    }
}

function toggleSectionSelection(secId) {
    if (STATE.selectedSectionIds.has(secId)) {
        STATE.selectedSectionIds.delete(secId);
        if (STATE.selectedSection && STATE.selectedSection.id === secId) {
            removeAllResizeHandles();
            if (STATE.selectedSection.element) {
                STATE.selectedSection.element.classList.remove('selected');
            }
            STATE.selectedSection = null;
            if (STATE.selectedSectionIds.size > 0) {
                const nextId = Array.from(STATE.selectedSectionIds)[0];
                const nextSec = findSectionById(nextId);
                if (nextSec) {
                    STATE.selectedSection = {
                        box_2d: [...nextSec.box_2d],
                        title: nextSec.title,
                        id: nextSec.id,
                        isCustom: !!nextSec.isCustom,
                        element: document.querySelector(`.bbox-element[data-section-id="${nextId}"]`)
                    };
                }
            }
        }
    } else {
        STATE.selectedSectionIds.add(secId);
        const sec = findSectionById(secId);
        if (sec) {
            STATE.selectedSection = {
                box_2d: [...sec.box_2d],
                title: sec.title,
                id: sec.id,
                isCustom: !!sec.isCustom,
                element: document.querySelector(`.bbox-element[data-section-id="${secId}"]`)
            };
        }
    }

    updateCanvasHighlights();
    updateMultiSelectionUI();
    updateSelectionUI();
}

function updateCanvasHighlights() {
    document.querySelectorAll('.bbox-element').forEach(el => {
        const secId = el.dataset.sectionId;
        const isSelected = STATE.selectedSection && STATE.selectedSection.id === secId;
        const isMulti = STATE.selectedSectionIds.has(secId);

        el.classList.toggle('selected', isSelected);
        el.classList.toggle('multi-selected', !isSelected && isMulti);
    });

    if (STATE.selectedSection && STATE.selectedSection.element) {
        attachResizeHandles(STATE.selectedSection.element);
    } else {
        removeAllResizeHandles();
    }
}

function deleteCustomSection(secId) {
    if (!STATE.session || !STATE.session.pages) return;
    const page = STATE.session.pages[STATE.currentPageIndex];
    if (!page || !page.custom_sections) return;

    const idx = page.custom_sections.findIndex(s => s.id === secId);
    if (idx !== -1) {
        const deleted = page.custom_sections.splice(idx, 1)[0];
        STATE.selectedSectionIds.delete(secId);

        if (STATE.selectedSection && STATE.selectedSection.id === secId) {
            clearSelection();
        }

        // Also remove extracted result if exists
        STATE.extractedSections.delete(secId);

        renderAllBoundingBoxes();
        populateSidebarSections();
        updateMultiSelectionUI();
        renderConsolidatedExcelSheet();

        showToast(`Deleted "${deleted.title}"`, 'info');
    }
}

function attachResizeHandles(boxEl) {
    removeAllResizeHandles();
    if (!boxEl) return;

    const edgeZones = [
        { handle: 'n', cls: 'edge-n' },
        { handle: 's', cls: 'edge-s' },
        { handle: 'w', cls: 'edge-w' },
        { handle: 'e', cls: 'edge-e' }
    ];

    edgeZones.forEach(edge => {
        const zoneEl = document.createElement('div');
        zoneEl.className = `bbox-edge-zone ${edge.cls}`;
        zoneEl.dataset.handle = edge.handle;

        zoneEl.addEventListener('mousedown', (e) => {
            if (e.button !== 0) return;
            e.stopPropagation();
            e.preventDefault();
            startResizing(e, edge.handle, boxEl);
        });

        boxEl.appendChild(zoneEl);
    });

    const cornerDefs = [
        { name: 'nw', cls: 'corner-nw' },
        { name: 'ne', cls: 'corner-ne' },
        { name: 'se', cls: 'corner-se' },
        { name: 'sw', cls: 'corner-sw' }
    ];

    cornerDefs.forEach(c => {
        const cornerEl = document.createElement('div');
        cornerEl.className = `bbox-corner-zone ${c.cls}`;
        cornerEl.dataset.handle = c.name;

        cornerEl.addEventListener('mousedown', (e) => {
            if (e.button !== 0) return;
            e.stopPropagation();
            e.preventDefault();
            startResizing(e, c.name, boxEl);
        });

        boxEl.appendChild(cornerEl);
    });

    updateHandleSizes(boxEl);
}

function updateHandleSizes(boxEl) {
    if (!boxEl) return;
    const z = Math.max(0.05, STATE.zoom || 1.0);

    const cornerSize = Math.max(20, Math.round(28 / z));
    const halfCorner = Math.round(cornerSize / 2);
    const edgeThickness = Math.max(20, Math.round(28 / z));
    const halfEdge = Math.round(edgeThickness / 2);

    const edgeN = boxEl.querySelector('.bbox-edge-zone.edge-n');
    if (edgeN) { edgeN.style.top = `-${halfEdge}px`; edgeN.style.height = `${edgeThickness}px`; edgeN.style.left = `${cornerSize}px`; edgeN.style.right = `${cornerSize}px`; }
    const edgeS = boxEl.querySelector('.bbox-edge-zone.edge-s');
    if (edgeS) { edgeS.style.bottom = `-${halfEdge}px`; edgeS.style.height = `${edgeThickness}px`; edgeS.style.left = `${cornerSize}px`; edgeS.style.right = `${cornerSize}px`; }
    const edgeW = boxEl.querySelector('.bbox-edge-zone.edge-w');
    if (edgeW) { edgeW.style.left = `-${halfEdge}px`; edgeW.style.width = `${edgeThickness}px`; edgeW.style.top = `${cornerSize}px`; edgeW.style.bottom = `${cornerSize}px`; }
    const edgeE = boxEl.querySelector('.bbox-edge-zone.edge-e');
    if (edgeE) { edgeE.style.right = `-${halfEdge}px`; edgeE.style.width = `${edgeThickness}px`; edgeE.style.top = `${cornerSize}px`; edgeE.style.bottom = `${cornerSize}px`; }

    const cNW = boxEl.querySelector('.bbox-corner-zone.corner-nw');
    if (cNW) { cNW.style.top = `-${halfCorner}px`; cNW.style.left = `-${halfCorner}px`; cNW.style.width = `${cornerSize}px`; cNW.style.height = `${cornerSize}px`; }
    const cNE = boxEl.querySelector('.bbox-corner-zone.corner-ne');
    if (cNE) { cNE.style.top = `-${halfCorner}px`; cNE.style.right = `-${halfCorner}px`; cNE.style.width = `${cornerSize}px`; cNE.style.height = `${cornerSize}px`; }
    const cSE = boxEl.querySelector('.bbox-corner-zone.corner-se');
    if (cSE) { cSE.style.bottom = `-${halfCorner}px`; cSE.style.right = `-${halfCorner}px`; cSE.style.width = `${cornerSize}px`; cSE.style.height = `${cornerSize}px`; }
    const cSW = boxEl.querySelector('.bbox-corner-zone.corner-sw');
    if (cSW) { cSW.style.bottom = `-${halfCorner}px`; cSW.style.left = `-${halfCorner}px`; cSW.style.width = `${cornerSize}px`; cSW.style.height = `${cornerSize}px`; }
}

function startResizing(e, handleType, boxEl) {
    STATE.isResizing = true;
    STATE.activeHandle = handleType;
    if (boxEl) boxEl.classList.add('resizing');
    STATE.resizeStart = {
        mouseX: e.clientX,
        mouseY: e.clientY,
        boxLeft: parseFloat(boxEl.style.left) || 0,
        boxTop: parseFloat(boxEl.style.top) || 0,
        boxWidth: parseFloat(boxEl.style.width) || 0,
        boxHeight: parseFloat(boxEl.style.height) || 0,
        element: boxEl
    };
}

function removeAllResizeHandles() {
    document.querySelectorAll('.bbox-edge-zone, .bbox-corner-zone').forEach(h => h.remove());
}

function clearSelection() {
    STATE.selectedSection = null;
    STATE.selectedSectionIds.clear();
    removeAllResizeHandles();
    document.querySelectorAll('.bbox-element').forEach(el => {
        el.classList.remove('selected');
        el.classList.remove('multi-selected');
        el.classList.remove('resizing');
    });
    document.querySelectorAll('.section-item-card').forEach(el => {
        el.classList.remove('active');
        el.classList.remove('checked');
        const chk = el.querySelector('.section-checkbox');
        if (chk) chk.checked = false;
    });
    elements.floatingActionBar.style.display = 'none';
    updateMultiSelectionUI();
}

function updateSelectionUI() {
    const count = STATE.selectedSectionIds.size;
    if (count === 0) {
        elements.floatingActionBar.style.display = 'none';
        return;
    }

    if (count === 1 && STATE.selectedSection) {
        const sec = STATE.selectedSection;
        elements.selectedSectionTitle.textContent = sec.title;
        elements.selectedSectionCoords.textContent = `Bounds: [${sec.box_2d.join(', ')}]`;
        elements.extractBtnText.textContent = '⚡ Extract This Section';
    } else {
        elements.selectedSectionTitle.textContent = `${count} Sections Selected`;
        elements.selectedSectionCoords.textContent = `Batch Selection (${count} items)`;
        elements.extractBtnText.textContent = `⚡ Extract Selected (${count})`;
    }

    elements.floatingActionBar.style.display = 'flex';
}

function updateMultiSelectionUI() {
    const allSecs = getAllCurrentPageSections();
    const totalCount = allSecs.length;
    const selectedCount = STATE.selectedSectionIds.size;

    if (elements.sectionCountBadge) {
        elements.sectionCountBadge.textContent = totalCount;
    }

    if (elements.selectAllSectionsCheckbox) {
        elements.selectAllSectionsCheckbox.checked = totalCount > 0 && selectedCount === totalCount;
        elements.selectAllSectionsCheckbox.indeterminate = selectedCount > 0 && selectedCount < totalCount;
    }

    if (elements.selectedCountBadge) {
        elements.selectedCountBadge.textContent = selectedCount;
    }

    if (elements.extractSelectedBtn) {
        elements.extractSelectedBtn.style.display = selectedCount > 0 ? 'inline-flex' : 'none';
        elements.extractSelectedBtn.textContent = `⚡ Extract Selected (${selectedCount})`;
    }

    // Update sidebar card checkboxes
    document.querySelectorAll('.section-item-card').forEach(card => {
        const id = card.dataset.sectionId;
        const isChecked = STATE.selectedSectionIds.has(id);
        const isActive = STATE.selectedSection && STATE.selectedSection.id === id;

        card.classList.toggle('checked', isChecked);
        card.classList.toggle('active', isActive);

        const chk = card.querySelector('.section-checkbox');
        if (chk) chk.checked = isChecked;
    });
}

// ==============================================================================
// CANVAS MOUSE INTERACTIONS & DRAWING MULTIPLE CUSTOM BOXES
// ==============================================================================

function setupCanvasInteractions() {
    let startX = 0, startY = 0;
    let imgCoordStart = { x: 0, y: 0 };
    let previewBoxEl = null;

    elements.canvasViewport.addEventListener('contextmenu', (e) => e.preventDefault());

    // Keyboard Shortcuts (Space to Pan)
    window.addEventListener('keydown', (e) => {
        if (document.activeElement.tagName === 'INPUT' || document.activeElement.tagName === 'TEXTAREA') return;

        if (e.code === 'Space' && !STATE.isSpacePressed) {
            STATE.isSpacePressed = true;
            updateViewportCursor();
        }
    });

    window.addEventListener('keyup', (e) => {
        if (e.code === 'Space') {
            STATE.isSpacePressed = false;
            updateViewportCursor();
        }
    });

    elements.canvasViewport.addEventListener('mousedown', (e) => {
        if (!STATE.session) return;

        // Ignore clicks on floating action bar, toolbar, buttons, handles, or hit zones
        if (e.target.closest('.floating-action-bar') ||
            e.target.closest('.canvas-toolbar') ||
            e.target.closest('.bbox-edge-zone') ||
            e.target.closest('.bbox-corner-zone')) {
            return;
        }

        // In Pan or non-draw mode, ignore clicks on bbox-element (handled by bbox-element mousedown)
        if (STATE.activeTool !== 'draw' && e.target.closest('.bbox-element') && !e.shiftKey && !e.ctrlKey && e.button === 0) {
            return;
        }

        // Deselect if clicking on empty canvas background in Pan mode or without modifier
        if (e.button === 0 && (e.target === elements.canvasViewport || e.target === elements.drawingImage)) {
            if (!STATE.isResizing && !STATE.isMovingBox && STATE.activeTool !== 'draw' && !e.shiftKey && !e.ctrlKey) {
                clearSelection();
            }
        }

        // PAN TRIGGER: Right Click, Middle Click, Spacebar + Click, or Pan Tool
        const isPanClick = e.button === 1 || e.button === 2 || STATE.isSpacePressed || STATE.activeTool === 'pan';
        if (isPanClick) {
            e.preventDefault();
            STATE.isPanning = true;
            startX = e.clientX - STATE.pan.x;
            startY = e.clientY - STATE.pan.y;
            updateViewportCursor();
            return;
        }

        // DRAW TRIGGER: Left Click in Draw mode on canvas background
        if (e.button === 0 && STATE.activeTool === 'draw' && !STATE.isSpacePressed && !STATE.isResizing && !STATE.isMovingBox) {
            const rect = elements.drawingContainer.getBoundingClientRect();
            const mouseX = e.clientX - rect.left;
            const mouseY = e.clientY - rect.top;

            imgCoordStart.x = mouseX / STATE.zoom;
            imgCoordStart.y = mouseY / STATE.zoom;

            if (imgCoordStart.x < 0 || imgCoordStart.y < 0 ||
                imgCoordStart.x > elements.drawingImage.naturalWidth ||
                imgCoordStart.y > elements.drawingImage.naturalHeight) {
                return;
            }

            STATE.isDrawing = true;

            // Ephemeral drawing preview box
            previewBoxEl = document.createElement('div');
            previewBoxEl.id = 'ephemeralDrawingPreview';
            previewBoxEl.className = 'custom-drag-box';
            previewBoxEl.style.left = `${imgCoordStart.x}px`;
            previewBoxEl.style.top = `${imgCoordStart.y}px`;
            previewBoxEl.style.width = '0px';
            previewBoxEl.style.height = '0px';

            const badge = document.createElement('div');
            badge.className = 'custom-drag-badge';
            badge.textContent = 'Drawing Box...';
            previewBoxEl.appendChild(badge);

            elements.drawingContainer.appendChild(previewBoxEl);
        }
    });

    window.addEventListener('mousemove', (e) => {
        // 1. PANNING
        if (STATE.isPanning) {
            STATE.pan.x = Math.round(e.clientX - startX);
            STATE.pan.y = Math.round(e.clientY - startY);
            applyTransform();
            return;
        }

        // 2. RESIZING ACTIVE BOUNDING BOX
        if (STATE.isResizing && STATE.resizeStart) {
            const rs = STATE.resizeStart;
            const handle = STATE.activeHandle;
            const imgW = elements.drawingImage.naturalWidth || 1000;
            const imgH = elements.drawingImage.naturalHeight || 1000;

            const dx = (e.clientX - rs.mouseX) / STATE.zoom;
            const dy = (e.clientY - rs.mouseY) / STATE.zoom;

            let newLeft = rs.boxLeft;
            let newTop = rs.boxTop;
            let newWidth = rs.boxWidth;
            let newHeight = rs.boxHeight;

            if (handle === 'e' || handle === 'ne' || handle === 'se') {
                newWidth = Math.min(imgW - rs.boxLeft, Math.max(20, rs.boxWidth + dx));
            } else if (handle === 'w' || handle === 'nw' || handle === 'sw') {
                const maxDx = rs.boxWidth - 20;
                const clampedDx = Math.min(maxDx, Math.max(-rs.boxLeft, dx));
                newLeft = rs.boxLeft + clampedDx;
                newWidth = rs.boxWidth - clampedDx;
            }

            if (handle === 's' || handle === 'se' || handle === 'sw') {
                newHeight = Math.min(imgH - rs.boxTop, Math.max(20, rs.boxHeight + dy));
            } else if (handle === 'n' || handle === 'ne' || handle === 'nw') {
                const maxDy = rs.boxHeight - 20;
                const clampedDy = Math.min(maxDy, Math.max(-rs.boxTop, dy));
                newTop = rs.boxTop + clampedDy;
                newHeight = rs.boxHeight - clampedDy;
            }

            rs.element.style.left = `${newLeft}px`;
            rs.element.style.top = `${newTop}px`;
            rs.element.style.width = `${newWidth}px`;
            rs.element.style.height = `${newHeight}px`;

            updateHandleSizes(rs.element);

            const ymin = Math.round((newTop / imgH) * 1000);
            const xmin = Math.round((newLeft / imgW) * 1000);
            const ymax = Math.round(((newTop + newHeight) / imgH) * 1000);
            const xmax = Math.round(((newLeft + newWidth) / imgW) * 1000);

            const clampedBox = [
                Math.max(0, Math.min(1000, Math.min(ymin, ymax))),
                Math.max(0, Math.min(1000, Math.min(xmin, xmax))),
                Math.max(0, Math.min(1000, Math.max(ymin, ymax))),
                Math.max(0, Math.min(1000, Math.max(xmin, xmax)))
            ];

            if (STATE.selectedSection) {
                STATE.selectedSection.box_2d = clampedBox;
                const secObj = findSectionById(STATE.selectedSection.id);
                if (secObj) secObj.box_2d = clampedBox;
                updateSelectionUI();
            }
            return;
        }

        // 3. MOVING ACTIVE BOUNDING BOX
        if (STATE.isMovingBox && STATE.moveStart) {
            const ms = STATE.moveStart;
            const imgW = elements.drawingImage.naturalWidth || 1000;
            const imgH = elements.drawingImage.naturalHeight || 1000;

            const dx = (e.clientX - ms.mouseX) / STATE.zoom;
            const dy = (e.clientY - ms.mouseY) / STATE.zoom;

            let newLeft = Math.max(0, Math.min(imgW - ms.boxWidth, ms.boxLeft + dx));
            let newTop = Math.max(0, Math.min(imgH - ms.boxHeight, ms.boxTop + dy));

            ms.element.style.left = `${newLeft}px`;
            ms.element.style.top = `${newTop}px`;

            const ymin = Math.round((newTop / imgH) * 1000);
            const xmin = Math.round((newLeft / imgW) * 1000);
            const ymax = Math.round(((newTop + ms.boxHeight) / imgH) * 1000);
            const xmax = Math.round(((newLeft + ms.boxWidth) / imgW) * 1000);

            const clampedBox = [
                Math.max(0, Math.min(1000, Math.min(ymin, ymax))),
                Math.max(0, Math.min(1000, Math.min(xmin, xmax))),
                Math.max(0, Math.min(1000, Math.max(ymin, ymax))),
                Math.max(0, Math.min(1000, Math.max(xmin, xmax)))
            ];

            if (STATE.selectedSection) {
                STATE.selectedSection.box_2d = clampedBox;
                const secObj = findSectionById(STATE.selectedSection.id);
                if (secObj) secObj.box_2d = clampedBox;
                updateSelectionUI();
            }
            return;
        }

        // 4. DRAWING CUSTOM BOX PREVIEW
        if (STATE.isDrawing && previewBoxEl) {
            const rect = elements.drawingContainer.getBoundingClientRect();
            const currentImgX = Math.max(0, Math.min(elements.drawingImage.naturalWidth, (e.clientX - rect.left) / STATE.zoom));
            const currentImgY = Math.max(0, Math.min(elements.drawingImage.naturalHeight, (e.clientY - rect.top) / STATE.zoom));

            const x0 = Math.min(imgCoordStart.x, currentImgX);
            const y0 = Math.min(imgCoordStart.y, currentImgY);
            const w = Math.abs(currentImgX - imgCoordStart.x);
            const h = Math.abs(currentImgY - imgCoordStart.y);

            previewBoxEl.style.left = `${x0}px`;
            previewBoxEl.style.top = `${y0}px`;
            previewBoxEl.style.width = `${w}px`;
            previewBoxEl.style.height = `${h}px`;
        }
    });

    window.addEventListener('mouseup', (e) => {
        if (STATE.isPanning) {
            STATE.isPanning = false;
            updateViewportCursor();
        }

        if (STATE.isResizing) {
            STATE.isResizing = false;
            if (STATE.resizeStart && STATE.resizeStart.element) {
                STATE.resizeStart.element.classList.remove('resizing');
            }
            STATE.activeHandle = null;
            STATE.resizeStart = null;
        }

        if (STATE.isMovingBox) {
            STATE.isMovingBox = false;
            STATE.moveStart = null;
        }

        if (STATE.isDrawing && previewBoxEl) {
            STATE.isDrawing = false;
            const w = parseFloat(previewBoxEl.style.width) || 0;
            const h = parseFloat(previewBoxEl.style.height) || 0;

            if (w > 20 && h > 20) {
                const imgW = elements.drawingImage.naturalWidth;
                const imgH = elements.drawingImage.naturalHeight;

                const x0 = parseFloat(previewBoxEl.style.left);
                const y0 = parseFloat(previewBoxEl.style.top);
                const x1 = x0 + w;
                const y1 = y0 + h;

                const box_2d = [
                    Math.round((y0 / imgH) * 1000),
                    Math.round((x0 / imgW) * 1000),
                    Math.round((y1 / imgH) * 1000),
                    Math.round((x1 / imgW) * 1000),
                ];

                // Create a persistent custom section
                const page = STATE.session.pages[STATE.currentPageIndex];
                if (!page.custom_sections) page.custom_sections = [];

                const customNum = page.custom_sections.length + 1;
                const customId = `custom_p${page.page_number}_${Date.now()}_${customNum}`;
                const newCustomSec = {
                    id: customId,
                    index: `C${customNum}`,
                    title: `Custom Section ${customNum}`,
                    box_2d: box_2d,
                    isCustom: true,
                    page_number: page.page_number
                };

                page.custom_sections.push(newCustomSec);

                // Remove the ephemeral preview element
                previewBoxEl.remove();
                previewBoxEl = null;

                // Re-render bounding boxes and select the new custom section
                renderAllBoundingBoxes();
                populateSidebarSections();

                const newBoxEl = document.querySelector(`.bbox-element[data-section-id="${customId}"]`);
                selectSection(newCustomSec, newBoxEl);

                // Asynchronously recognize the authentic section heading / title from the drawing crop
                fetch('/api/section/detect-title', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        session_id: STATE.session.session_id,
                        page_number: page.page_number,
                        box_2d: box_2d
                    })
                }).then(res => res.json()).then(data => {
                    if (data && data.title && data.title !== 'Custom Section') {
                        newCustomSec.title = data.title;
                        const badge = document.querySelector(`.bbox-element[data-section-id="${customId}"] .bbox-badge`);
                        if (badge) {
                            badge.textContent = `[${newCustomSec.index}] ${newCustomSec.title}`;
                        }
                        const sidebarCard = document.querySelector(`.section-item-card[data-section-id="${customId}"] .section-name`);
                        if (sidebarCard) {
                            sidebarCard.textContent = newCustomSec.title;
                        }
                        if (STATE.selectedSection && STATE.selectedSection.id === customId) {
                            STATE.selectedSection.title = newCustomSec.title;
                            updateSelectionUI();
                        }
                    }
                }).catch(err => {
                    console.log('Title detection fallback:', err);
                });

                showToast(`Created ${newCustomSec.title}`, 'success');

            } else {
                previewBoxEl.remove();
                previewBoxEl = null;
            }
        }
    });

    // NATURAL MOUSE WHEEL & PINCH ZOOM
    elements.canvasViewport.addEventListener('wheel', (e) => {
        if (!STATE.session) return;
        e.preventDefault();

        const rect = elements.canvasViewport.getBoundingClientRect();
        const mouseX = e.clientX - rect.left;
        const mouseY = e.clientY - rect.top;

        if (e.ctrlKey || e.metaKey) {
            const delta = Math.max(-80, Math.min(80, e.deltaY));
            const zoomMultiplier = Math.exp(-delta * 0.0035);
            setZoom(STATE.zoom * zoomMultiplier, mouseX, mouseY);
        } else {
            STATE.pan.x = Math.round(STATE.pan.x - e.deltaX);
            STATE.pan.y = Math.round(STATE.pan.y - e.deltaY);
            applyTransform();
        }
    }, { passive: false });
}

// ==============================================================================
// ON-DEMAND SINGLE & MULTI-SECTION EXTRACTION ENGINE
// ==============================================================================

async function extractCurrentSelection() {
    if (!STATE.session) {
        showToast('Please upload a drawing first.', 'error');
        return;
    }

    if (!STATE.selectedSection) {
        const allSecs = getAllCurrentPageSections();
        if (allSecs.length > 0) {
            selectSection(allSecs[0], null);
        } else {
            showToast('Please select a section or draw a box on the drawing first.', 'info');
            return;
        }
    }

    // Sync latest box_2d directly from the selected DOM element before extracting!
    if (STATE.selectedSection && STATE.selectedSection.element) {
        const el = STATE.selectedSection.element;
        const imgW = elements.drawingImage.naturalWidth || 1000;
        const imgH = elements.drawingImage.naturalHeight || 1000;
        const left = parseFloat(el.style.left) || 0;
        const top = parseFloat(el.style.top) || 0;
        const width = parseFloat(el.style.width) || 0;
        const height = parseFloat(el.style.height) || 0;

        const ymin = Math.max(0, Math.min(1000, Math.round((top / imgH) * 1000)));
        const xmin = Math.max(0, Math.min(1000, Math.round((left / imgW) * 1000)));
        const ymax = Math.max(0, Math.min(1000, Math.round(((top + height) / imgH) * 1000)));
        const xmax = Math.max(0, Math.min(1000, Math.round(((left + width) / imgW) * 1000)));

        STATE.selectedSection.box_2d = [
            Math.min(ymin, ymax),
            Math.min(xmin, xmax),
            Math.max(ymin, ymax),
            Math.max(xmin, xmax)
        ];
    }

    const currentSel = STATE.selectedSection;
    const pageNum = STATE.session.pages[STATE.currentPageIndex].page_number;

    showLoading(
        'Extracting Section Data',
        `Analyzing and extracting parameters for "${currentSel.title}" with AI Vision...`
    );

    elements.extractSpinner.style.display = 'inline-block';
    elements.extractBtnText.textContent = 'Extracting JSON...';
    elements.extractSelectionBtn.disabled = true;
    elements.jsonStatusChip.textContent = 'Extracting...';

    updateSectionStatus(currentSel.id, 'extracting');

    try {
        const response = await fetch('/api/extract/section', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                session_id: STATE.session.session_id,
                page_number: pageNum,
                box_2d: currentSel.box_2d,
                mode: STATE.currentMode,
                section_title: currentSel.title
            })
        });

        if (!response.ok) {
            const err = await response.json();
            throw new Error(err.detail || 'Extraction failed.');
        }

        const data = await response.json();
        STATE.extractedSections.set(currentSel.id, data);

        // Adopt authentic section title extracted from the image if clear
        const extractedTitle = data.section_title ||
            (data.result && data.result.sections && data.result.sections[0] && data.result.sections[0].section_name);

        if (extractedTitle && extractedTitle !== 'Drawing Section' && !extractedTitle.toLowerCase().startsWith('custom')) {
            currentSel.title = extractedTitle;
            elements.selectedSectionTitle.textContent = extractedTitle;

            const secObj = findSectionById(currentSel.id);
            if (secObj) secObj.title = extractedTitle;

            if (currentSel.element) {
                const badge = currentSel.element.querySelector('.bbox-badge');
                if (badge) {
                    const prefix = currentSel.isCustom ? `[${secObj?.index || 'C'}] ` : `[${secObj?.index}] `;
                    badge.textContent = `${prefix}${extractedTitle}`;
                }
            }

            const sidebarCard = document.querySelector(`.section-item-card[data-section-id="${currentSel.id}"]`);
            if (sidebarCard) {
                const nameEl = sidebarCard.querySelector('.section-name');
                if (nameEl) nameEl.textContent = extractedTitle;
            }
        }

        hideLoading();
        renderConsolidatedExcelSheet(currentSel.id);
        updateSectionStatus(currentSel.id, 'extracted');

        document.querySelector('[data-tab="jsonTab"]').click();
        showToast(`Extracted data for "${currentSel.title}"!`, 'success');

    } catch (err) {
        hideLoading();
        showToast(`Extraction Error: ${err.message}`, 'error');
        updateSectionStatus(currentSel.id, 'pending');
        elements.jsonStatusChip.textContent = 'Error';
    } finally {
        elements.extractSpinner.style.display = 'none';
        elements.extractBtnText.textContent = '⚡ Extract This Section';
        elements.extractSelectionBtn.disabled = false;
    }
}

async function extractSelectedSections() {
    if (!STATE.session) {
        showToast('Please upload a drawing first.', 'error');
        return;
    }

    if (STATE.selectedSectionIds.size === 0) {
        showToast('Please select one or more sections first.', 'info');
        return;
    }

    const selectedIds = Array.from(STATE.selectedSectionIds);
    const selectedSectionsList = [];
    const pageNum = STATE.session.pages[STATE.currentPageIndex].page_number;

    selectedIds.forEach(id => {
        const sec = findSectionById(id);
        if (sec) {
            // Update box_2d if element exists on canvas
            const el = document.querySelector(`.bbox-element[data-section-id="${id}"]`);
            let box = [...sec.box_2d];
            if (el) {
                const imgW = elements.drawingImage.naturalWidth || 1000;
                const imgH = elements.drawingImage.naturalHeight || 1000;
                const left = parseFloat(el.style.left) || 0;
                const top = parseFloat(el.style.top) || 0;
                const width = parseFloat(el.style.width) || 0;
                const height = parseFloat(el.style.height) || 0;

                const ymin = Math.max(0, Math.min(1000, Math.round((top / imgH) * 1000)));
                const xmin = Math.max(0, Math.min(1000, Math.round((left / imgW) * 1000)));
                const ymax = Math.max(0, Math.min(1000, Math.round(((top + height) / imgH) * 1000)));
                const xmax = Math.max(0, Math.min(1000, Math.round(((left + width) / imgW) * 1000)));
                box = [Math.min(ymin, ymax), Math.min(xmin, xmax), Math.max(ymin, ymax), Math.max(xmin, xmax)];
                sec.box_2d = box;
            }

            selectedSectionsList.push({
                id: sec.id,
                page_number: pageNum,
                box_2d: box,
                section_title: sec.title
            });
        }
    });

    if (selectedSectionsList.length === 0) return;

    showLoading(
        `Extracting ${selectedSectionsList.length} Selected Sections`,
        `Analyzing ${selectedSectionsList.length} user-selected regions concurrently with AI Vision in parallel...`
    );

    selectedSectionsList.forEach(s => updateSectionStatus(s.id, 'extracting'));

    try {
        const response = await fetch('/api/extract/selected-sections', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                session_id: STATE.session.session_id,
                mode: STATE.currentMode,
                sections: selectedSectionsList
            })
        });

        if (!response.ok) {
            const err = await response.json();
            throw new Error(err.detail || 'Batch selected extraction failed.');
        }

        const results = await response.json();

        results.forEach((resItem, idx) => {
            const reqItem = selectedSectionsList[idx];
            const secId = resItem.id || (reqItem && reqItem.id) || resItem.section_title;
            STATE.extractedSections.set(secId, resItem);
            updateSectionStatus(secId, 'extracted');

            // Update title if discovered from image
            const bgExtractedTitle = resItem.section_title ||
                (resItem.result && resItem.result.sections && resItem.result.sections[0] && resItem.result.sections[0].section_name);
            if (bgExtractedTitle && bgExtractedTitle !== 'Drawing Section' && !bgExtractedTitle.toLowerCase().startsWith('custom')) {
                const secObj = findSectionById(secId);
                if (secObj) secObj.title = bgExtractedTitle;

                const sidebarCard = document.querySelector(`.section-item-card[data-section-id="${secId}"]`);
                if (sidebarCard) {
                    const nameEl = sidebarCard.querySelector('.section-name');
                    if (nameEl) nameEl.textContent = bgExtractedTitle;
                }
                const overlayBox = document.querySelector(`.bbox-element[data-section-id="${secId}"]`);
                if (overlayBox) {
                    const badge = overlayBox.querySelector('.bbox-badge');
                    if (badge) {
                        const prefix = secObj?.isCustom ? `[${secObj?.index || 'C'}] ` : `[${secObj?.index}] `;
                        badge.textContent = `${prefix}${bgExtractedTitle}`;
                    }
                }
            }
        });

        hideLoading();
        renderConsolidatedExcelSheet();

        document.querySelector('[data-tab="jsonTab"]').click();
        showToast(`Extracted data for ${results.length} selected sections!`, 'success');

    } catch (err) {
        hideLoading();
        showToast(`Selected Extraction Error: ${err.message}`, 'error');
        selectedSectionsList.forEach(s => updateSectionStatus(s.id, 'pending'));
    }
}

async function extractAllSectionsDirectly() {
    if (!STATE.session) {
        showToast('Please upload a drawing first.', 'error');
        return;
    }

    const page = STATE.session.pages[STATE.currentPageIndex];
    if (!page) return;

    const allSecs = getAllCurrentPageSections();
    if (allSecs.length === 0) return;

    showLoading(
        'Extracting Complete Sections Data',
        'Processing all detected and custom sections concurrently with AI Vision in parallel...'
    );

    allSecs.forEach(sec => updateSectionStatus(sec.id, 'extracting'));

    try {
        const sectionsToExtract = allSecs.map(sec => ({
            id: sec.id,
            page_number: page.page_number,
            box_2d: sec.box_2d,
            section_title: sec.title
        }));

        const response = await fetch('/api/extract/selected-sections', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                session_id: STATE.session.session_id,
                mode: STATE.currentMode,
                sections: sectionsToExtract
            })
        });

        if (!response.ok) {
            const err = await response.json();
            throw new Error(err.detail || 'Complete extraction failed.');
        }

        const results = await response.json();

        results.forEach((resItem, idx) => {
            const reqItem = sectionsToExtract[idx];
            const secId = resItem.id || (reqItem && reqItem.id) || resItem.section_title;
            STATE.extractedSections.set(secId, resItem);
            updateSectionStatus(secId, 'extracted');
        });

        hideLoading();
        renderConsolidatedExcelSheet();

        document.querySelector('[data-tab="jsonTab"]').click();
        showToast(`Extracted complete drawing data across all ${results.length} sections!`, 'success');

    } catch (err) {
        hideLoading();
        showToast(`Extraction Error: ${err.message}`, 'error');
    }
}

// ==============================================================================
// EXCEL-LIKE SPREADSHEET VISUALIZATION ENGINE
// ==============================================================================

function setupExcelInteractions() {
    elements.excelFormulaInput.addEventListener('input', (e) => {
        const filterText = e.target.value.toLowerCase().trim();
        filterExcelRows(filterText);
    });

    elements.toggleRawJsonBtn.addEventListener('click', () => {
        const isShown = elements.rawJsonPanel.style.display === 'block';
        elements.rawJsonPanel.style.display = isShown ? 'none' : 'block';
        elements.toggleRawJsonBtn.classList.toggle('active', !isShown);
    });

    if (elements.closeRawJsonBtn) {
        elements.closeRawJsonBtn.addEventListener('click', () => {
            elements.rawJsonPanel.style.display = 'none';
            elements.toggleRawJsonBtn.classList.remove('active');
        });
    }

    elements.exportCsvBtn.addEventListener('click', exportCurrentToExcel);
}

function renderConsolidatedExcelSheet(focusedSectionId = null) {
    if (!STATE.extractedSections || STATE.extractedSections.size === 0) {
        renderJsonOutput(null, 'No Sections Extracted');
        return;
    }

    let groupedSections = [];
    let combinedJson = {
        metadata: STATE.session?.pages[STATE.currentPageIndex]?.metadata || {},
        sections: []
    };

    const allPageSecs = getAllCurrentPageSections();
    const processedIds = new Set();

    // 1. Process all known sections for this page in order
    allPageSecs.forEach(sec => {
        if (STATE.extractedSections.has(sec.id)) {
            const data = STATE.extractedSections.get(sec.id);
            processedIds.add(sec.id);

            const res = data.result || {};
            const extractedImageName = res.sections && res.sections[0] && res.sections[0].section_name;
            const sName = (extractedImageName && extractedImageName !== 'Drawing Section' && !extractedImageName.toLowerCase().startsWith('custom'))
                ? extractedImageName
                : (data.section_title || sec.title || 'Drawing Section');

            let sVals = [];

            if (Array.isArray(res.sections) && res.sections.length > 0) {
                res.sections.forEach(s => {
                    if (Array.isArray(s.values)) {
                        sVals = sVals.concat(s.values);
                    }
                });
            } else if (Array.isArray(res)) {
                res.forEach(item => {
                    if (item.label && item.value) sVals.push(item);
                });
            }

            groupedSections.push({
                section_id: sec.id,
                section_name: sName,
                values: sVals
            });

            combinedJson.sections.push({
                section_name: sName,
                values: sVals
            });
        }
    });

    // 2. Process any other extracted items in session
    STATE.extractedSections.forEach((data, secId) => {
        if (!processedIds.has(secId)) {
            const res = data.result || {};
            const extractedImageName = res.sections && res.sections[0] && res.sections[0].section_name;
            const sName = (extractedImageName && extractedImageName !== 'Drawing Section' && !extractedImageName.toLowerCase().startsWith('custom'))
                ? extractedImageName
                : (data.section_title || 'Drawing Section');

            let sVals = [];

            if (Array.isArray(res.sections) && res.sections.length > 0) {
                res.sections.forEach(s => {
                    if (Array.isArray(s.values)) {
                        sVals = sVals.concat(s.values);
                    }
                });
            } else if (Array.isArray(res)) {
                res.forEach(item => {
                    if (item.label && item.value) sVals.push(item);
                });
            }

            groupedSections.push({
                section_id: secId,
                section_name: sName,
                values: sVals
            });

            combinedJson.sections.push({
                section_name: sName,
                values: sVals
            });
        }
    });

    if (focusedSectionId) {
        const activeIdx = groupedSections.findIndex(s => s.section_id === focusedSectionId);
        if (activeIdx > 0) {
            const [activeSec] = groupedSections.splice(activeIdx, 1);
            groupedSections.unshift(activeSec);
        }
    }

    let allValues = [];
    groupedSections.forEach(sec => {
        sec.values.forEach(v => allValues.push({ ...v, section: sec.section_name }));
    });

    STATE.currentGroupedSections = groupedSections;
    STATE.currentValuesList = allValues;

    const totalExtracted = STATE.extractedSections.size;
    const totalKnown = allPageSecs.length;

    elements.currentJsonTitle.textContent = focusedSectionId && STATE.extractedSections.has(focusedSectionId)
        ? `${STATE.extractedSections.get(focusedSectionId).section_title || 'Section'} (${totalExtracted} sections total)`
        : `Consolidated Drawing Data (${totalExtracted} sections)`;

    elements.jsonStatusChip.textContent = totalExtracted >= totalKnown ? 'Complete (All Sections)' : `Extracted (${totalExtracted}/${totalKnown})`;
    elements.jsonCodeOutput.textContent = JSON.stringify(combinedJson, null, 2);

    if (elements.excelSheetTabName) {
        elements.excelSheetTabName.textContent = `Sheet1: ${totalExtracted} Sections (${allValues.length} rows)`;
    }

    if (elements.excelRowCount) {
        elements.excelRowCount.textContent = `Rows: ${allValues.length} (${totalExtracted} Sections)`;
    }

    if (elements.excelActiveMode) {
        elements.excelActiveMode.textContent = `Mode: ${STATE.currentMode.charAt(0).toUpperCase() + STATE.currentMode.slice(1)}`;
    }

    renderExcelGrid(groupedSections);
}

function renderJsonOutput(jsonData, sectionTitle) {
    if (jsonData) {
        renderConsolidatedExcelSheet(STATE.selectedSection?.id);
    } else {
        elements.currentJsonTitle.textContent = sectionTitle || 'Extracted Bridge Sheet';
        elements.jsonStatusChip.textContent = 'Ready';
        elements.jsonCodeOutput.textContent = '{}';
        renderExcelGrid([]);
    }
}

function renderExcelGrid(groupedSections) {
    elements.excelGridBody.innerHTML = '';

    const pageMeta = STATE.session?.pages[STATE.currentPageIndex]?.metadata || {};
    const gadName = STATE.session?.filename ? STATE.session.filename.replace(/\.[^/.]+$/, '') : 'Bridge GAD';

    let globalRowIndex = 1;

    // Helper to render a general row
    function renderRow(label, exVal, prVal, isBanner = false) {
        const rowNum = globalRowIndex++;
        const tr = document.createElement('tr');
        tr.className = isBanner ? 'excel-section-banner-row' : 'excel-row';
        tr.dataset.rowIndex = rowNum;
        tr.dataset.sectionParent = label;

        if (isBanner) {
            tr.innerHTML = `
                <td class="excel-row-num">§</td>
                <td colspan="3" class="excel-section-banner-cell" style="background-color: #1F3864; color: #ffffff; font-weight: 800; padding: 0.5rem 0.85rem; letter-spacing: 0.05em;">
                    --- ${escapeHtml(label.toUpperCase())} ---
                </td>
            `;
        } else {
            const exDisplay = exVal !== undefined && exVal !== null ? String(exVal) : '';
            const prDisplay = prVal !== undefined && prVal !== null ? String(prVal) : '';

            tr.innerHTML = `
                <td class="excel-row-num">${rowNum}</td>
                <td class="excel-cell excel-cell-label" data-col="A" data-row="${rowNum}"><strong>${escapeHtml(label)}</strong></td>
                <td class="excel-cell excel-cell-val" data-col="B" data-row="${rowNum}" style="color: var(--text-primary); text-align: center;">${escapeHtml(exDisplay)}</td>
                <td class="excel-cell excel-cell-val excel-cell-proposed" data-col="C" data-row="${rowNum}" style="color: #ff3333; font-weight: 600; text-align: center;">${escapeHtml(prDisplay)}</td>
            `;

            tr.querySelectorAll('.excel-cell').forEach(cell => {
                cell.addEventListener('click', () => {
                    document.querySelectorAll('.excel-cell').forEach(c => c.classList.remove('active-cell'));
                    cell.classList.add('active-cell');

                    const col = cell.dataset.col;
                    const row = cell.dataset.row;
                    STATE.activeCellCoord = `${col}${row}`;
                    elements.excelNameBox.textContent = STATE.activeCellCoord;
                    elements.excelFormulaInput.value = cell.textContent.trim();
                });
            });
        }

        elements.excelGridBody.appendChild(tr);
    }

    // 1. GAD NAME
    renderRow("GAD NAME *", gadName, gadName);

    // 2. COLOR
    renderRow("COLOR", "BLACK", "RED");

    // 3. CORE METADATA
    renderRow("BRIDGE NUMBER *", pageMeta.bridge_no || '', pageMeta.bridge_no || '');
    renderRow("RDSO NO. *", pageMeta.rdso_no || '', pageMeta.rdso_no || '');
    renderRow("BRIDGE Type *", pageMeta.bridge_type || '', pageMeta.bridge_type || '');

    // 4. METADATA (BOX)
    renderRow("METADATA (BOX)", "", "", true);
    renderRow("NO OF CELLS / SPAN *", pageMeta['No of cells/span'] || '', pageMeta['No of cells/span'] || '');
    renderRow("SPAN SIZE *", pageMeta['Span size'] || '', pageMeta['Span size'] || '');
    renderRow("BOX HEIGHT ( only for rcc box * )", pageMeta['box height'] || '', pageMeta['box height'] || '');

    // 5. EXTRACTED DRAWING SECTIONS
    if (groupedSections && groupedSections.length > 0) {
        groupedSections.forEach(sec => {
            renderRow(sec.section_name, "", "", true);
            (sec.values || []).forEach(v => {
                const isPr = STATE.currentMode === 'proposed';
                const exV = isPr ? '' : (v.value || '');
                const prV = isPr ? (v.value || '') : '';
                renderRow(v.label || '', exV, prV);
            });
        });
    }

    const firstCell = elements.excelGridBody.querySelector('.excel-cell');
    if (firstCell) {
        firstCell.classList.add('active-cell');
        elements.excelNameBox.textContent = 'A1';
        elements.excelFormulaInput.value = firstCell.textContent.trim();
    }
}

function filterExcelRows(searchText) {
    const rows = elements.excelGridBody.querySelectorAll('.excel-row');
    const headerRows = elements.excelGridBody.querySelectorAll('.excel-section-header-row');
    let visibleCount = 0;

    rows.forEach(r => {
        const label = (r.querySelector('.excel-cell-label')?.textContent || '').toLowerCase();
        const val = (r.querySelector('.excel-cell-val')?.textContent || '').toLowerCase();
        const unit = (r.querySelector('.excel-cell-unit')?.textContent || '').toLowerCase();

        if (!searchText || label.includes(searchText) || val.includes(searchText) || unit.includes(searchText)) {
            r.style.display = '';
            visibleCount++;
        } else {
            r.style.display = 'none';
        }
    });

    headerRows.forEach(hr => {
        const sName = hr.dataset.sectionName;
        if (!searchText) {
            hr.style.display = '';
        } else {
            const hasVisibleChild = Array.from(rows).some(r => r.dataset.sectionParent === sName && r.style.display !== 'none');
            hr.style.display = hasVisibleChild ? '' : 'none';
        }
    });

    if (elements.excelRowCount) {
        elements.excelRowCount.textContent = `Rows: ${visibleCount}`;
    }
}

async function exportCurrentToExcel() {
    if (!STATE.session) {
        showToast('No active drawing session to export.', 'error');
        return;
    }

    const gadName = STATE.session.filename ? STATE.session.filename.replace(/\.[^/.]+$/, '') : 'Bridge_GAD';

    // Pack existing mode data
    const existingSections = [];
    const exMap = STATE.extractedSectionsByMode['existing'] || new Map();
    exMap.forEach((data) => {
        const res = data.result || {};
        if (Array.isArray(res.sections)) {
            existingSections.push(...res.sections);
        } else if (res.sections) {
            existingSections.push(res.sections);
        }
    });

    // Pack proposed mode data
    const proposedSections = [];
    const prMap = STATE.extractedSectionsByMode['proposed'] || new Map();
    prMap.forEach((data) => {
        const res = data.result || {};
        if (Array.isArray(res.sections)) {
            proposedSections.push(...res.sections);
        } else if (res.sections) {
            proposedSections.push(res.sections);
        }
    });

    // If only one mode has been extracted so far, use current grouped sections for active mode
    if (existingSections.length === 0 && proposedSections.length === 0 && STATE.currentGroupedSections) {
        if (STATE.currentMode === 'proposed') {
            proposedSections.push(...STATE.currentGroupedSections);
        } else {
            existingSections.push(...STATE.currentGroupedSections);
        }
    }

    const pageMeta = STATE.session.pages[STATE.currentPageIndex]?.metadata || {};

    const payload = {
        gad_name: gadName,
        session_id: STATE.session.session_id,
        existing_data: {
            metadata: pageMeta,
            sections: existingSections
        },
        proposed_data: {
            metadata: pageMeta,
            sections: proposedSections
        },
        active_mode: STATE.currentMode
    };

    showToast('Generating styled 3-column Excel workbook...', 'info');

    try {
        const response = await fetch('/api/export/excel', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        if (!response.ok) {
            throw new Error(`Export failed with status ${response.status}`);
        }

        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        const safeTitle = gadName.replace(/[^a-zA-Z0-9_\-]/g, '_');
        a.download = `${safeTitle}_bridge_details.xlsx`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);

        showToast('Downloaded Styled Excel Workbook (.xlsx)!', 'success');

    } catch (err) {
        console.error('Excel export error:', err);
        showToast(`Excel generation error: ${err.message}`, 'error');
    }
}

// ==============================================================================
// SIDEBAR SECTIONS LIST & MULTI-SELECTION
// ==============================================================================

function populateSidebarSections() {
    elements.sectionsList.innerHTML = '';
    const allSections = getAllCurrentPageSections();

    if (!allSections || allSections.length === 0) {
        elements.sectionsList.innerHTML = '<div class="empty-sections-msg">No sections on this page. Draw a custom box on the drawing to create one.</div>';
        updateMultiSelectionUI();
        return;
    }

    allSections.forEach((sec) => {
        const card = document.createElement('div');
        card.className = 'section-item-card';
        if (sec.isCustom) card.classList.add('is-custom');
        if (STATE.selectedSection && STATE.selectedSection.id === sec.id) card.classList.add('active');
        if (STATE.selectedSectionIds.has(sec.id)) card.classList.add('checked');
        card.dataset.sectionId = sec.id;

        const isExtracted = STATE.extractedSections.has(sec.id);
        const statusClass = isExtracted ? 'status-extracted' : 'status-pending';
        const statusText = isExtracted ? 'Extracted' : 'Pending';
        const isChecked = STATE.selectedSectionIds.has(sec.id);

        card.innerHTML = `
            <div class="section-item-left">
                <input type="checkbox" class="section-checkbox" ${isChecked ? 'checked' : ''} title="Select for batch extraction">
                <span class="section-num-badge ${sec.isCustom ? 'custom-badge-num' : ''}">${sec.index}</span>
                <div class="section-text-info">
                    <div class="section-title-row">
                        <span class="section-name">${escapeHtml(sec.title)}</span>
                        ${sec.isCustom ? '<span class="custom-tag">Custom</span>' : ''}
                    </div>
                    <span class="section-bounds-hint">[${sec.box_2d.join(', ')}]</span>
                </div>
            </div>
            <div class="section-item-actions">
                ${sec.isCustom ? `
                    <button class="btn-delete-section" title="Delete custom section">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <polyline points="3 6 5 6 21 6"></polyline>
                            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
                        </svg>
                    </button>
                ` : ''}
                <button class="quick-extract-btn" title="Extract this section immediately">
                    ⚡ Extract
                </button>
                <span class="section-status ${statusClass}" id="status_${sec.id}">${statusText}</span>
            </div>
        `;

        // Checkbox click
        const chk = card.querySelector('.section-checkbox');
        chk.addEventListener('click', (e) => {
            e.stopPropagation();
            toggleSectionSelection(sec.id);
        });

        // Delete button click
        const delBtn = card.querySelector('.btn-delete-section');
        if (delBtn) {
            delBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                deleteCustomSection(sec.id);
            });
        }

        // Quick Extract button click
        const quickBtn = card.querySelector('.quick-extract-btn');
        quickBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            const overlayBox = document.querySelector(`.bbox-element[data-section-id="${sec.id}"]`);
            selectSection(sec, overlayBox);
            extractCurrentSelection();
        });

        // Card body click
        card.addEventListener('click', (e) => {
            if (e.shiftKey || e.ctrlKey) {
                toggleSectionSelection(sec.id);
            } else {
                const overlayBox = document.querySelector(`.bbox-element[data-section-id="${sec.id}"]`);
                selectSection(sec, overlayBox);
            }
        });

        elements.sectionsList.appendChild(card);
    });

    updateMultiSelectionUI();
}

function highlightSidebarSection(sectionId) {
    document.querySelectorAll('.section-item-card').forEach(c => {
        c.classList.toggle('active', c.dataset.sectionId === sectionId);
    });
}

function updateSectionStatus(sectionId, status) {
    const el = document.getElementById(`status_${sectionId}`);
    if (el) {
        el.className = `section-status status-${status}`;
        el.textContent = status.charAt(0).toUpperCase() + status.slice(1);
    }
}

function populateMetadata(metadata) {
    if (!metadata) return;
    elements.metaBridgeNo.textContent = metadata.bridge_no || '-';
    elements.metaRdsoNo.textContent = metadata.rdso_no || '-';
    elements.metaBridgeType.textContent = metadata.bridge_type || '-';
    elements.metaCellsSpan.textContent = metadata['No of cells/span'] || '-';
    elements.metaSpanSize.textContent = metadata['Span size'] || '-';
    elements.metaBoxHeight.textContent = metadata['box height'] || '-';
    elements.metaColor.textContent = metadata.color || STATE.currentMode;
}

// ==============================================================================
// EXPORT MERGED JSON & CLIPBOARD
// ==============================================================================

function setupExportHandlers() {
    elements.exportMergedBtn.addEventListener('click', async () => {
        if (!STATE.session) {
            showToast('No active drawing session.', 'error');
            return;
        }

        try {
            const resp = await fetch(`/api/session/${STATE.session.session_id}/export`);
            if (!resp.ok) throw new Error('Export failed.');
            const mergedJson = await resp.json();

            const blob = new Blob([JSON.stringify(mergedJson, null, 2)], { type: 'application/json' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `${STATE.session.filename.replace(/\.[^/.]+$/, '')}_extracted_bridge_data.json`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);

            showToast('Exported complete consolidated JSON!', 'success');
        } catch (err) {
            showToast(`Export Error: ${err.message}`, 'error');
        }
    });

    elements.copyJsonBtn.addEventListener('click', copyTableToClipboard);
}

function copyTableToClipboard() {
    if (!STATE.session) {
        showToast('No session data to copy.', 'error');
        return;
    }

    const gadName = STATE.session.filename ? STATE.session.filename.replace(/\.[^/.]+$/, '') : 'Bridge_GAD';
    const pageMeta = STATE.session.pages[STATE.currentPageIndex]?.metadata || {};

    let tsv = `GAD NAME *\t${gadName}\t\n`;
    tsv += `\tEXISTING BRIDGE DETAILS\tPROPOSE BRIDGE DETAIL\n`;
    tsv += `COLOR\tBLACK\tRED\n`;
    tsv += `BRIDGE NUMBER *\t${pageMeta.bridge_no || ''}\t${pageMeta.bridge_no || ''}\n`;
    tsv += `RDSO NO. *\t${pageMeta.rdso_no || ''}\t${pageMeta.rdso_no || ''}\n`;
    tsv += `BRIDGE Type *\t${pageMeta.bridge_type || ''}\t${pageMeta.bridge_type || ''}\n\n`;

    tsv += `--- METADATA (BOX) ---\t\t\n`;
    tsv += `NO OF CELLS / SPAN *\t${pageMeta['No of cells/span'] || ''}\t${pageMeta['No of cells/span'] || ''}\n`;
    tsv += `SPAN SIZE *\t${pageMeta['Span size'] || ''}\t${pageMeta['Span size'] || ''}\n`;
    tsv += `BOX HEIGHT ( only for rcc box * )\t${pageMeta['box height'] || ''}\t${pageMeta['box height'] || ''}\n\n`;

    if (STATE.currentGroupedSections) {
        STATE.currentGroupedSections.forEach(sec => {
            tsv += `--- ${sec.section_name.toUpperCase()} ---\t\t\n`;
            (sec.values || []).forEach(v => {
                const isPr = STATE.currentMode === 'proposed';
                const exVal = isPr ? '' : (v.value || '');
                const prVal = isPr ? (v.value || '') : '';
                tsv += `${v.label || ''}\t${exVal}\t${prVal}\n`;
            });
            tsv += `\n`;
        });
    }

    navigator.clipboard.writeText(tsv).then(() => {
        showToast('Copied 3-column table format to clipboard!', 'success');
    }).catch(() => {
        const text = elements.jsonCodeOutput.textContent;
        navigator.clipboard.writeText(text).then(() => {
            showToast('JSON copied to clipboard!', 'success');
        });
    });
}

// ==============================================================================
// UTILITIES (TOAST & MODAL)
// ==============================================================================

function showLoading(title, message) {
    elements.loadingTitle.textContent = title;
    elements.loadingMessage.textContent = message;
    elements.loadingModal.style.display = 'flex';
}

function hideLoading() {
    elements.loadingModal.style.display = 'none';
}

function showToast(message, type = 'info') {
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    elements.toastContainer.appendChild(toast);
    setTimeout(() => toast.remove(), 3500);
}

function escapeHtml(str) {
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}
