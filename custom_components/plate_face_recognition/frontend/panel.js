/**
 * Home Assistant Custom Sidebar Panel for Face & License Plate Management
 * <plate-face-panel>
 */

class PlateFacePanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this._hass = null;
    this._persons = [];
    this._loading = false;
    this._showAddModal = false;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._initialized) {
      this._initialized = true;
      this.render();
      this.loadPersons();
    }
  }

  async loadPersons() {
    if (!this._hass) return;
    this._loading = true;
    this.render();
    try {
      const resp = await this._hass.fetchWithAuth('/api/plate_face_recognition/persons');
      if (resp.ok) {
        const data = await resp.json();
        this._persons = data.persons || [];
      }
    } catch (e) {
      console.error('Failed to load persons:', e);
    } finally {
      this._loading = false;
      this.render();
    }
  }

  async uploadPhoto(personName, file) {
    if (!file || !personName) return;
    const formData = new FormData();
    formData.append('person', personName);
    formData.append('file', file);

    try {
      const resp = await this._hass.fetchWithAuth('/api/plate_face_recognition/upload', {
        method: 'POST',
        body: formData,
      });
      if (resp.ok) {
        await this.loadPersons();
      } else {
        alert('Upload fehlgeschlagen.');
      }
    } catch (e) {
      console.error('Upload error:', e);
      alert('Fehler beim Hochladen.');
    }
  }

  async deletePhoto(personName, filename) {
    if (!confirm(`Foto ${filename} wirklich löschen?`)) return;
    try {
      const resp = await this._hass.fetchWithAuth(
        `/api/plate_face_recognition/photo/${encodeURIComponent(personName)}/${encodeURIComponent(filename)}`,
        { method: 'DELETE' }
      );
      if (resp.ok) {
        await this.loadPersons();
      }
    } catch (e) {
      console.error('Delete error:', e);
    }
  }

  async addPerson(name, initialPlate, file) {
    if (!name.trim()) return;
    try {
      const resp = await this._hass.fetchWithAuth('/api/plate_face_recognition/persons', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: name.trim() }),
      });
      if (resp.ok) {
        if (initialPlate && initialPlate.trim()) {
          await this.addPlate(name.trim(), initialPlate.trim());
        }
        if (file) {
          await this.uploadPhoto(name.trim(), file);
        } else {
          await this.loadPersons();
        }
        this._showAddModal = false;
        this.render();
      }
    } catch (e) {
      console.error('Add person error:', e);
    }
  }

  async deletePerson(name) {
    if (!confirm(`Person "${name}" und alle zugehörigen Fotos wirklich löschen?`)) return;
    try {
      const resp = await this._hass.fetchWithAuth(
        `/api/plate_face_recognition/persons/${encodeURIComponent(name)}`,
        { method: 'DELETE' }
      );
      if (resp.ok) {
        await this.loadPersons();
      }
    } catch (e) {
      console.error('Delete person error:', e);
    }
  }

  async addPlate(person, plate) {
    if (!plate.trim()) return;
    try {
      await this._hass.fetchWithAuth('/api/plate_face_recognition/plates', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ person, plate: plate.trim(), action: 'add' }),
      });
      await this.loadPersons();
    } catch (e) {
      console.error('Add plate error:', e);
    }
  }

  async removePlate(person, plate) {
    try {
      await this._hass.fetchWithAuth('/api/plate_face_recognition/plates', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ person, plate, action: 'remove' }),
      });
      await this.loadPersons();
    } catch (e) {
      console.error('Remove plate error:', e);
    }
  }

  render() {
    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          padding: 24px;
          background: var(--primary-background-color, #fafafa);
          color: var(--primary-text-color, #212121);
          font-family: var(--paper-font-body1_-_font-family, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif);
          min-height: 100vh;
          box-sizing: border-box;
        }

        .header {
          display: flex;
          justify-content: space-between;
          align-items: center;
          margin-bottom: 24px;
          flex-wrap: wrap;
          gap: 12px;
        }

        h1 {
          margin: 0;
          font-size: 24px;
          font-weight: 600;
          display: flex;
          align-items: center;
          gap: 10px;
        }

        .btn {
          background: var(--primary-color, #03a9f4);
          color: #ffffff;
          border: none;
          padding: 10px 18px;
          border-radius: 8px;
          cursor: pointer;
          font-weight: 500;
          display: inline-flex;
          align-items: center;
          gap: 8px;
          transition: filter 0.2s;
        }
        .btn:hover {
          filter: brightness(1.1);
        }
        .btn.secondary {
          background: var(--secondary-background-color, #eceff1);
          color: var(--primary-text-color, #212121);
        }
        .btn.danger {
          background: #e74c3c;
          color: #fff;
        }

        .grid {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
          gap: 20px;
        }

        .card {
          background: var(--card-background-color, #ffffff);
          border-radius: 12px;
          padding: 20px;
          box-shadow: 0 2px 8px rgba(0,0,0,0.06);
          border: 1px solid var(--divider-color, rgba(0,0,0,0.08));
          display: flex;
          flex-direction: column;
          gap: 16px;
        }

        .card-header {
          display: flex;
          justify-content: space-between;
          align-items: center;
          border-bottom: 1px solid var(--divider-color, rgba(0,0,0,0.08));
          padding-bottom: 12px;
        }

        .person-name {
          font-size: 18px;
          font-weight: 600;
        }

        .plates-section {
          display: flex;
          flex-direction: column;
          gap: 8px;
        }

        .plates-list {
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
        }

        .plate-chip {
          background: var(--primary-color, #03a9f4);
          color: #fff;
          font-family: monospace;
          font-size: 13px;
          font-weight: bold;
          padding: 4px 10px;
          border-radius: 6px;
          display: inline-flex;
          align-items: center;
          gap: 6px;
        }

        .plate-chip .remove {
          cursor: pointer;
          font-weight: bold;
          opacity: 0.8;
        }
        .plate-chip .remove:hover {
          opacity: 1;
        }

        .inline-input-row {
          display: flex;
          gap: 8px;
        }
        .inline-input-row input {
          flex: 1;
          padding: 6px 10px;
          border-radius: 6px;
          border: 1px solid var(--divider-color, #ccc);
          background: var(--card-background-color, #fff);
          color: var(--primary-text-color, #212121);
        }

        .photos-grid {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(70px, 1fr));
          gap: 10px;
        }

        .photo-wrap {
          position: relative;
          width: 70px;
          height: 70px;
          border-radius: 8px;
          overflow: hidden;
          background: #eee;
        }

        .photo-wrap img {
          width: 100%;
          height: 100%;
          object-fit: cover;
        }

        .photo-wrap .del-btn {
          position: absolute;
          top: 2px;
          right: 2px;
          background: rgba(231, 76, 60, 0.85);
          color: #fff;
          border: none;
          border-radius: 50%;
          width: 20px;
          height: 20px;
          cursor: pointer;
          display: flex;
          align-items: center;
          justify-content: center;
          font-size: 11px;
        }

        .drop-zone {
          border: 2px dashed var(--divider-color, #ccc);
          border-radius: 8px;
          padding: 16px;
          text-align: center;
          cursor: pointer;
          font-size: 13px;
          color: var(--secondary-text-color, #666);
          transition: background 0.2s, border-color 0.2s;
        }
        .drop-zone:hover {
          background: rgba(3, 169, 244, 0.05);
          border-color: var(--primary-color, #03a9f4);
        }

        .modal-overlay {
          position: fixed;
          top: 0; left: 0; right: 0; bottom: 0;
          background: rgba(0,0,0,0.5);
          display: flex;
          align-items: center;
          justify-content: center;
          z-index: 1000;
        }

        .modal {
          background: var(--card-background-color, #fff);
          border-radius: 12px;
          padding: 24px;
          width: 90%;
          max-width: 440px;
          display: flex;
          flex-direction: column;
          gap: 16px;
          box-shadow: 0 10px 25px rgba(0,0,0,0.2);
        }

        .modal input {
          width: 100%;
          padding: 10px;
          box-sizing: border-box;
          border-radius: 6px;
          border: 1px solid var(--divider-color, #ccc);
          background: var(--card-background-color, #fff);
          color: var(--primary-text-color, #212121);
        }
      </style>

      <div class="header">
        <h1>👤🚗 Gesichts- & Kennzeichen-Verwaltung</h1>
        <div style="display: flex; gap: 8px;">
          <button class="btn secondary" id="btn-reload">🔄 Aktualisieren</button>
          <button class="btn" id="btn-add-person">+ Neue Person</button>
        </div>
      </div>

      ${this._loading ? '<p>Lade Personen & Fotos...</p>' : ''}

      <div class="grid">
        ${this._persons.map(p => this.renderPersonCard(p)).join('')}
        ${!this._loading && this._persons.length === 0 ? '<p>Noch keine Personen angelegt. Klicke auf "+ Neue Person".</p>' : ''}
      </div>

      ${this._showAddModal ? this.renderAddModal() : ''}
    `;

    this.attachEvents();
  }

  renderPersonCard(p) {
    return `
      <div class="card" data-person="${p.name}">
        <div class="card-header">
          <div class="person-name">👤 ${p.name}</div>
          <button class="btn danger" style="padding: 4px 8px; font-size: 12px;" data-del-person="${p.name}">Löschen</button>
        </div>

        <div class="plates-section">
          <div style="font-size: 13px; font-weight: 500;">🚗 Kennzeichen:</div>
          <div class="plates-list">
            ${p.plates && p.plates.length > 0 
              ? p.plates.map(pl => `
                  <div class="plate-chip">
                    ${pl}
                    <span class="remove" data-del-plate="${pl}" data-person="${p.name}">×</span>
                  </div>
                `).join('')
              : '<span style="font-size: 12px; color: var(--secondary-text-color);">Keine Kennzeichen</span>'
            }
          </div>
          <div class="inline-input-row" style="margin-top: 4px;">
            <input type="text" placeholder="Z.B. B MW 1234" class="plate-input" data-person="${p.name}" />
            <button class="btn secondary" style="padding: 6px 12px; font-size: 12px;" data-add-plate="${p.name}">Hinzufügen</button>
          </div>
        </div>

        <div style="font-size: 13px; font-weight: 500;">📸 Gesichter (${p.photos.length}):</div>
        <div class="photos-grid">
          ${p.photos.map(ph => `
            <div class="photo-wrap">
              <img src="${ph.url}" alt="${ph.filename}" />
              <button class="del-btn" data-del-photo="${ph.filename}" data-person="${p.name}">✕</button>
            </div>
          `).join('')}
        </div>

        <div class="drop-zone" data-upload-person="${p.name}">
          📷 Foto hierher ziehen oder klicken zum Hochladen
          <input type="file" accept="image/*" style="display:none;" data-file-input="${p.name}" />
        </div>
      </div>
    `;
  }

  renderAddModal() {
    return `
      <div class="modal-overlay" id="modal-overlay">
        <div class="modal">
          <h2 style="margin: 0; font-size: 18px;">Neue Person anlegen</h2>
          <input type="text" id="modal-name" placeholder="Name der Person (z.B. Max Mustermann)" />
          <input type="text" id="modal-plate" placeholder="Optionales Kennzeichen (z.B. B MW 1234)" />
          <div>
            <label style="font-size: 13px; font-weight: 500; display: block; margin-bottom: 4px;">Optionales erstes Foto:</label>
            <input type="file" id="modal-file" accept="image/*" />
          </div>
          <div style="display: flex; justify-content: flex-end; gap: 8px; margin-top: 10px;">
            <button class="btn secondary" id="modal-cancel">Abbrechen</button>
            <button class="btn" id="modal-save">Speichern</button>
          </div>
        </div>
      </div>
    `;
  }

  attachEvents() {
    const root = this.shadowRoot;

    // Reload
    root.getElementById('btn-reload')?.addEventListener('click', () => this.loadPersons());

    // Add Person open modal
    root.getElementById('btn-add-person')?.addEventListener('click', () => {
      this._showAddModal = true;
      this.render();
    });

    // Modal events
    root.getElementById('modal-cancel')?.addEventListener('click', () => {
      this._showAddModal = false;
      this.render();
    });

    root.getElementById('modal-save')?.addEventListener('click', () => {
      const name = root.getElementById('modal-name')?.value || '';
      const plate = root.getElementById('modal-plate')?.value || '';
      const fileInput = root.getElementById('modal-file');
      const file = fileInput?.files?.[0] || null;
      this.addPerson(name, plate, file);
    });

    // Delete person buttons
    root.querySelectorAll('[data-del-person]').forEach(btn => {
      btn.addEventListener('click', () => this.deletePerson(btn.dataset.delPerson));
    });

    // Delete photo buttons
    root.querySelectorAll('[data-del-photo]').forEach(btn => {
      btn.addEventListener('click', () => {
        this.deletePhoto(btn.dataset.person, btn.dataset.delPhoto);
      });
    });

    // Add plate buttons
    root.querySelectorAll('[data-add-plate]').forEach(btn => {
      btn.addEventListener('click', () => {
        const person = btn.dataset.addPlate;
        const input = root.querySelector(`.plate-input[data-person="${person}"]`);
        if (input && input.value) {
          this.addPlate(person, input.value);
          input.value = '';
        }
      });
    });

    // Delete plate buttons
    root.querySelectorAll('[data-del-plate]').forEach(btn => {
      btn.addEventListener('click', () => {
        this.removePlate(btn.dataset.person, btn.dataset.delPlate);
      });
    });

    // Upload drop zones & file inputs
    root.querySelectorAll('[data-upload-person]').forEach(zone => {
      const person = zone.dataset.uploadPerson;
      const fileInput = root.querySelector(`[data-file-input="${person}"]`);

      zone.addEventListener('click', () => fileInput?.click());

      zone.addEventListener('dragover', (e) => {
        e.preventDefault();
        zone.style.background = 'rgba(3, 169, 244, 0.15)';
      });

      zone.addEventListener('dragleave', () => {
        zone.style.background = '';
      });

      zone.addEventListener('drop', (e) => {
        e.preventDefault();
        zone.style.background = '';
        if (e.dataTransfer?.files?.[0]) {
          this.uploadPhoto(person, e.dataTransfer.files[0]);
        }
      });

      fileInput?.addEventListener('change', () => {
        if (fileInput.files?.[0]) {
          this.uploadPhoto(person, fileInput.files[0]);
        }
      });
    });
  }
}

customElements.define('plate-face-panel', PlateFacePanel);
