<template>
  <div class="control-room" :class="{ 'dark-theme': isDarkMode }">
    <header class="header">
      <h1>Skate Contest - Control Room</h1>
      <div class="header-controls">
        <button class="btn theme small" @click="openQrModal" title="Show QR Code for Judges">
          📱 QR Connect
        </button>
        <select v-model="exportScoreMode" class="export-mode-select" v-if="competitionId" title="Export Layout Settings">
            <option value="all">📊 All Scores</option>
            <option value="best_only">⭐ Best Score Only</option>
            <option value="runs_only">🏃 Runs Only</option>
            <option value="none">🔒 Ranks Only (No Scores)</option>
        </select>
        <button class="btn success small" @click="downloadResults" v-if="competitionId">
          📥 Export Results
        </button>
        <button class="btn-theme" @click="toggleTheme">
          {{ isDarkMode ? '☀️ Light' : '🌙 Dark' }}
        </button>
        <button class="btn warning small" v-if="isLive" @click="quitLiveMode">
          ⏹️ EXIT LIVE
        </button>
        <div v-if="isLive" class="live-indicator">🔴 LIVE</div>
      </div>
    </header>

    <section v-if="!isLive" class="setup-section card">
      <h2>1. Event Setup & Registration</h2>

      <div v-if="!competitionId" class="setup-options">
        <div class="form-group load-box" v-if="existingCompetitions.length > 0">
          <h3>Load Existing Competition</h3>
          <select v-model="selectedCompetitionId" v-if="activeCompetitions.length > 0">
            <option disabled value="">-- Select an event --</option>
            <option v-for="comp in activeCompetitions" :key="comp.id" :value="comp.id">
              {{ comp.event_date }} - {{ comp.name }}
            </option>
          </select>
          <p v-else class="info-message" style="margin: 0;">
            All saved competitions are archived.
          </p>
          <div class="load-actions-row">
            <button
              class="btn primary"
              @click="loadCompetition"
              :disabled="!selectedCompetitionId"
            >
              Load
            </button>
            <button class="btn theme" @click="openManageModal">
              🗂️ Manage Competitions
              <span v-if="archivedCompetitionsCount > 0" class="archived-count-pill">
                {{ archivedCompetitionsCount }} archived
              </span>
            </button>
          </div>
        </div>

        <hr v-if="existingCompetitions.length > 0" />

        <div class="form-group">
          <h3>Create New Competition</h3>
          <label>Competition Name:</label>
          <input v-model="competitionName" type="text" placeholder="e.g., Summer Jam 2026" />
          <label>Event Date:</label>
          <input v-model="eventDate" type="date" />
          <button class="btn primary" @click="createCompetition">Create Competition</button>
        </div>
      </div>

      <div v-else class="registration-panel">
        <div class="success-message" style="display: flex; justify-content: space-between; align-items: center;">
          <span>Active Event: {{ competitionName }} (ID: {{ competitionId }})</span>
          <button class="btn danger small" @click="closeCompetition">⬅️ New / Switch Event</button>
        </div>

        <div class="split-panel">
          <div class="import-box">
            <h3>Import from Excel</h3>
            <input type="file" accept=".xlsx" @change="uploadExcel" />
            <div v-if="uploadMessage" class="info-message">{{ uploadMessage }}</div>
          </div>
          <div class="manual-box">
            <h3>Manual Entry (Wildcard)</h3>
            <div class="input-row-small">
              <input v-model="newSkaterFirstName" type="text" placeholder="First Name" />
              <input v-model="newSkaterLastName" type="text" placeholder="Last Name" />
              <input v-model="newSkaterCategory" list="manual-category-options" type="text" placeholder="Category" />
              <datalist id="manual-category-options">
                <option v-for="cat in manualCategoryOptions" :key="cat" :value="cat" />
              </datalist>
              <input v-model="newSkaterNationality" type="text" placeholder="Nationality (e.g. FRA)" maxlength="3" />
              <button class="btn primary" @click="addSkaterManually">Add Skater</button>
            </div>
            <div v-if="manualAddMessage" class="info-message">{{ manualAddMessage }}</div>
          </div>

          <div class="logo-box">
            <h3>Event Logo</h3>
            <input type="file" accept="image/*" @change="uploadLogo" />
            <div class="preview-container">
               <img v-if="competitionLogoUrl" :src="competitionLogoUrl" class="preview-logo" />
               <span v-else class="info-message">No logo selected</span>
            </div>
          </div>
        </div>

        <div class="skaters-list-container">
          <h3>Registered Skaters ({{ registeredSkaters.length }})</h3>
          <ul class="skaters-list">
            <li v-for="skater in registeredSkaters" :key="skater.id">
              <strong>{{ skater.first_name }} {{ skater.last_name }}</strong>
              - {{ skater.category }} ({{ skater.nationality }})
            </li>
            <li v-if="registeredSkaters.length === 0" class="empty-list">No skaters registered yet.</li>
          </ul>
        </div>
      </div>
    </section>

    <section v-if="competitionId && !isLive" class="sandbox-section card">
      <h2>2. Tournament Sandbox (Pools & Heats)</h2>

      <div class="sandbox-filters">
        <div class="form-group">
          <label>Category:</label>
          <select v-model="selectedCategoryId" @change="fetchPools">
            <option disabled value="">-- Select Category --</option>
            <option v-for="cat in categories" :key="cat.id" :value="cat.id">{{ cat.name }}</option>
          </select>
        </div>
        <div class="form-group">
          <label>Phase:</label>
          <select v-model="selectedPhase" @change="fetchPools">
            <option value="Qualifications">Qualifications</option>
            <option value="Semi-Final">Semi-Final</option>
            <option value="Final">Final</option>
          </select>
        </div>

        <div class="pdf-controls" v-if="pools.length > 0">
          <button class="btn theme small" @click="downloadStartListPDF">🖨️ Print Start List</button>
          <button class="btn theme small" @click="downloadRankingPDF">🏆 Print Ranking</button>
        </div>
      </div>

      <div v-if="selectedCategoryId && selectedPhase" class="sandbox-workspace">
        <div class="pool-controls" style="display: flex; justify-content: space-between; align-items: center;">
          <div style="display: flex; gap: 10px;">
            <input v-model="newPoolName" type="text" placeholder="New Pool Name (e.g. Heat 1)" />
            <button class="btn primary" @click="createNewPool">+ Create Pool</button>
          </div>

          <button v-if="selectedPhase === 'Qualifications'" class="btn warning" @click="autoGenerateQualifs">
            ⚡ Auto-Generate Initial Heats
          </button>
        </div>

        <p class="drag-instruction">💡 Pro-tip: Drag skaters between pools. The list will gracefully open to show your drop position!</p>

        <div class="pools-grid" @dragleave="onDragLeaveGlobal">
          <!-- UNASSIGNED POOL -->
          <div class="pool-card unassigned-pool"
               @dragover.prevent="onDragOverPool($event, null)"
               @drop.prevent="onDropSkater">
            <h3>Unassigned Skaters ({{ unassignedSkaters.length }})</h3>
            <ul class="skater-assign-list">
              <li v-for="(skater, index) in unassignedSkaters" :key="skater.id"
                  draggable="true"
                  @dragstart="onDragStart($event, skater, null)"
                  @dragend="onDragEnd"
                  @dragover.prevent="onDragOverSkater($event, null, index)"
                  class="draggable-item"
                  :class="{
                    'drag-over-top': dragOverInfo.poolId === null && dragOverInfo.index === index && dragOverInfo.position === 'top',
                    'drag-over-bottom': dragOverInfo.poolId === null && dragOverInfo.index === index && dragOverInfo.position === 'bottom'
                  }">
                <span>≡ {{ skater.first_name }} {{ skater.last_name }}</span>
              </li>
              <li v-if="unassignedSkaters.length === 0" class="empty-list">All skaters assigned!</li>
            </ul>
          </div>

          <!-- ACTIVE POOLS -->
          <div v-for="pool in pools" :key="pool.id" class="pool-card"
               @dragover.prevent="onDragOverPool($event, pool.id)"
               @drop.prevent="onDropSkater">
            <h3>{{ pool.name }} ({{ pool.competitors.length }})</h3>
            <ul class="skater-assign-list">
              <li v-for="(skater, index) in pool.competitors" :key="skater.competitor_id"
                  draggable="true"
                  @dragstart="onDragStart($event, skater, pool.id)"
                  @dragend="onDragEnd"
                  @dragover.prevent="onDragOverSkater($event, pool.id, index)"
                  class="draggable-item"
                  :class="{
                    'drag-over-top': dragOverInfo.poolId === pool.id && dragOverInfo.index === index && dragOverInfo.position === 'top',
                    'drag-over-bottom': dragOverInfo.poolId === pool.id && dragOverInfo.index === index && dragOverInfo.position === 'bottom'
                  }">
                <span>≡ {{ index + 1 }}. {{ skater.first_name }} {{ skater.last_name }}</span>
              </li>
              <li v-if="pool.competitors.length === 0" class="empty-list">Empty pool. Drop skaters here.</li>
            </ul>
          </div>
        </div>

        <hr style="margin: 20px 0;" />

        <div class="auto-generate-box">
          <h3>Auto-Generate Next Phase</h3>
          <p>Takes the Top N from the current phase, reverses their order, and distributes them into new pools.</p>
          <div class="input-row-small horizontal">
            <select v-model="genNextPhase">
              <option value="Semi-Final">To Semi-Final</option>
              <option value="Final">To Final</option>
            </select>
            <input v-model.number="genTopN" type="number" placeholder="Top N (e.g. 16)" title="Top N Skaters to Qualify" />
            <input v-model.number="genPoolCount" type="number" placeholder="Pools (e.g. 4)" title="Number of Pools to Create" />
            <button class="btn warning" @click="generateNextPhase">⚡ Generate</button>
          </div>
        </div>
      </div>

      <hr style="margin: 30px 0;" />

      <h2>3. Start Live Event</h2>
      <div class="live-start-options">
        <div class="form-group">
          <label>Number of Judges:</label>
          <select v-model="judgeCount" @change="saveState">
            <option :value="3">3 Judges</option>
            <option :value="5">5 Judges</option>
          </select>
        </div>
        <div class="form-group">
          <label>Max Runs per Skater:</label>
          <select v-model="maxRuns" @change="saveState">
            <option :value="2">2 Runs</option>
            <option :value="3">3 Runs</option>
          </select>
        </div>
        <div class="form-group" style="width: 100%;">
          <label>Judge Names (Optional):</label>
          <div style="display: flex; gap: 15px; flex-wrap: wrap;">
             <div v-for="i in judgeCount" :key="'name'+i" style="display: flex; align-items: center; gap: 5px;">
                <strong>J{{ i }}</strong>
                <input type="text" v-model="judgeNames[i]" @change="updateLiveMeta" placeholder="Name" style="width: 130px;" />
             </div>
          </div>
        </div>
        <button class="btn danger large wide" @click="startLiveEvent" :disabled="!competitionId">GO LIVE</button>
      </div>
    </section>

    <section v-if="isLive" class="live-section card">
      <h2>Live Control Dashboard <span class="highlight-phase">- {{ selectedPhase.toUpperCase() }}</span></h2>

      <div class="live-context-bar">
        <div class="form-group">
          <label>Active Category:</label>
          <select v-model="selectedCategoryId" @change="fetchPools">
            <option disabled value="">-- Select Category --</option>
            <option v-for="cat in categories" :key="cat.id" :value="cat.id">{{ cat.name }}</option>
          </select>
        </div>
        <div class="form-group">
          <label>Active Phase:</label>
          <select v-model="selectedPhase" @change="fetchPools">
            <option value="Qualifications">Qualifications</option>
            <option value="Semi-Final">Semi-Final</option>
            <option value="Final">Final</option>
          </select>
        </div>
        <div class="form-group">
          <label>Displayed Run Scores:</label>
          <input v-model.number="currentRunNumber" type="number" min="1" :max="maxRuns" />
        </div>
        <div class="form-group">
          <label>Phase Total Runs:</label>
          <select v-model="maxRuns">
            <option :value="2">2 Runs</option>
            <option :value="3">3 Runs</option>
          </select>
        </div>
      </div>

      <div v-if="pools.length > 0" class="live-pools-grid">
        <div v-for="pool in pools" :key="pool.id" class="pool-card live-pool-card">
          <h3>{{ pool.name }}</h3>
          <ul class="skater-assign-list">
            <li v-for="(skater, index) in pool.competitors" :key="skater.competitor_id"
                :class="{ 'active-skater': currentCompetitorId === skater.competitor_id }">
              <span class="skater-name-block">
                {{ index + 1 }}. {{ skater.first_name }} {{ skater.last_name }}
                <span v-if="skater.current_run_score !== null && skater.current_run_score !== undefined"
                      class="inline-score-badge"
                      :class="{ 'dns-badge-small': skater.current_run_score < 0 }">
                  {{ skater.current_run_score < 0 ? 'DNS' : skater.current_run_score.toFixed(1) }}
                </span>
              </span>
              <div class="call-buttons-group">
                <button
                  v-for="r in maxRuns" :key="'btn'+r"
                  class="btn small"
                  :class="currentCompetitorId === skater.competitor_id && currentRunNumber === r ? 'warning' : 'primary'"
                  @click="callSkater(skater.competitor_id, skater.first_name, skater.last_name, r)"
                  :disabled="isVotingOpen && !(currentCompetitorId === skater.competitor_id && currentRunNumber === r)"
                >
                  {{ currentCompetitorId === skater.competitor_id && currentRunNumber === r ? '🔄 R' + r : 'Run ' + r }}
                </button>
              </div>
            </li>
          </ul>
        </div>
      </div>
      <div v-else class="info-message">No pools found for this category and phase. Please set them up in the Sandbox.</div>

      <div class="call-skater-panel" v-if="currentCompetitorId">
        <div class="active-call-info">
          <h3>On Course: {{ currentSkaterName }} (Run {{ currentRunNumber }})</h3>
        </div>
        <div class="input-row">
          <button class="btn warning large" @click="openVoting" :disabled="isVotingOpen || finalScore !== null">
            {{ isVotingOpen ? 'Voting is Open' : (finalScore !== null ? '✔ Run Scored' : '1. Open Voting') }}
          </button>
          <button class="btn danger large" @click="markDNS" :disabled="isVotingOpen || finalScore !== null">☠️ 2. Mark DNS</button>
        </div>
      </div>

      <div v-if="currentCompetitorId && finalScore === null" class="voting-status-panel card-inner">
        <div class="panel-header">
          <h3>Judges Scoring & Override</h3>
          <span class="instruction-text" v-if="isVotingOpen">
            ⌨️ Auto-validates when leaving a box (or press <strong>Enter ↵</strong> / tap <strong>Validate</strong>).
          </span>
        </div>

        <div class="judges-grid">
          <div v-for="i in judgeCount" :key="i"
               class="judge-indicator"
               :class="{ 'voted': receivedScores[i] !== undefined, 'invalid-score': judgeScoreErrors[i] }">
            <div class="judge-header">
               Judge {{ i }}
               <span v-if="judgeNames && judgeNames[i]"><br/>({{ judgeNames[i] }})</span>
            </div>

            <input
              :id="'judge-input-' + i"
              v-if="isVotingOpen"
              type="number"
              inputmode="decimal"
              :enterkeyhint="i < judgeCount ? 'next' : 'done'"
              v-model.number="organizerScores[i]"
              @keydown.enter="submitIndividualScore(i, { focusNext: true, showAlert: true })"
              @blur="submitIndividualScore(i, { focusNext: false, showAlert: false })"
              @input="clearScoreError(i)"
              :placeholder="receivedScores[i] !== undefined ? receivedScores[i].toFixed(1) : '...'"
              min="0" max="100" step="0.1"
              class="judge-score-input"
            />
          </div>
        </div>

        <div v-if="isVotingOpen" class="validate-scores-row">
          <span v-if="hasInvalidOrganizerScore" class="score-error-text">
            ⚠️ Scores must be between 0 and 100.
          </span>
          <button
            class="btn success"
            @click="submitAllPendingScores"
            :disabled="!hasPendingOrganizerScores"
          >
            ✔ Validate Scores
          </button>
        </div>
      </div>

      <div v-if="finalScore !== null" class="result-panel">
        <h3>Final Score for Run {{ currentRunNumber }}</h3>
        <div class="score-display">
          <span v-if="finalScore < 0">DNS</span>
          <span v-else>{{ finalScore.toFixed(2) }}</span>
        </div>
      </div>

      <hr style="margin: 30px 0;" />

      <div class="leaderboard-panel card">
        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 15px;">
           <h2>Live Leaderboard <span class="highlight-phase">- {{ selectedPhase.toUpperCase() }}</span></h2>
           <div style="display: flex; gap: 10px; align-items: center; background: #ffe0b2; padding: 5px 15px; border-radius: 20px; border: 1px solid #ff9800;">
              <strong style="color: #e65100;">✂️ Cut Line (Top N):</strong>
              <input v-model.number="cutThreshold" type="number" min="0" style="width: 70px; padding: 5px; text-align: center;" placeholder="0" title="Set to 0 to hide" />
           </div>
        </div>
        <div class="table-responsive">
          <table class="leaderboard-table">
            <thead>
              <tr>
                <th class="col-rank">Rank</th>
                <th class="col-skater">Skater</th>
                <th class="col-run" v-for="i in maxRuns" :key="'th'+i">Run {{ i }}</th>
                <th class="col-score">Best Score</th>
              </tr>
            </thead>
            <tbody>
              <template v-for="(entry, index) in liveLeaderboard" :key="index">
                <tr :class="{
                  'dns-row': entry.score < 0,
                  'cut-row-indicator': cutThreshold > 0 && index === cutThreshold
                }">
                  <td class="col-rank">
                    <span v-if="entry.score >= 0" class="rank-badge">{{ index + 1 }}</span>
                    <span v-else class="rank-badge dns-badge">-</span>
                  </td>
                  <td class="col-skater">
                    <div class="lb-skater-name">{{ entry.name }}</div>
                    <div class="lb-meta">{{ entry.nationality }} - {{ entry.category }}</div>
                  </td>

                  <td class="col-run" v-for="i in maxRuns" :key="'td'+i">
                    <div class="run-score-cell">
                        <span v-if="entry.run_scores && entry.run_scores[i] !== undefined && entry.run_scores[i] >= 0">
                          {{ entry.run_scores[i].toFixed(2) }}
                          <button class="edit-icon-btn" @click="openEditModal(entry, i)" title="Quick Edit">✏️</button>
                        </span>
                        <span v-else-if="entry.run_scores && entry.run_scores[i] < 0" class="dns-text">
                          DNS
                          <button class="edit-icon-btn" @click="openEditModal(entry, i)" title="Quick Edit">✏️</button>
                        </span>
                        <span v-else class="run-empty">-</span>
                    </div>
                  </td>

                  <td class="col-score highlight">
                    <span v-if="entry.score < 0" class="dns-text">DNS</span>
                    <span v-else>{{ entry.score.toFixed(2) }}</span>
                  </td>
                </tr>
              </template>
              <tr v-if="liveLeaderboard.length === 0">
                <td :colspan="3 + maxRuns" class="empty-state">No scores recorded yet.</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="podium-control-panel" style="margin-top: 20px;">
        <button class="btn success large wide" @click="triggerPodium">🏆 SHOW PODIUM (END CONTEST)</button>
      </div>
    </section>

    <!-- FENÊTRE MODALE DE QUICK EDIT -->
    <div class="modal-overlay" v-if="isEditModalOpen" @click.self="isEditModalOpen = false">
      <div class="modal-content">
        <h3 class="modal-title">Edit Scores</h3>
        <p class="modal-subtitle">{{ editSkaterName }} - Run {{ editRunNumber }}</p>

        <div class="edit-judges-list">
          <div class="form-group edit-judge-row" v-for="j in judgeCount" :key="'edit'+j">
            <label>Judge {{ j }}
              <span v-if="judgeNames[j]">({{ judgeNames[j] }})</span>:
            </label>
            <input type="number" v-model.number="editScores[j]" min="0" max="100" step="0.1" />
          </div>
        </div>

        <div class="modal-actions" style="margin-top: 20px; display: flex; gap: 10px; justify-content: flex-end;">
          <button class="btn" @click="isEditModalOpen = false">Cancel</button>
          <button class="btn success" @click="saveEditedScores">Save & Broadcast</button>
        </div>
      </div>
    </div>

    <!-- FENÊTRE MODALE DU QR CODE -->
    <div class="modal-overlay" v-if="isQrModalOpen" @click.self="isQrModalOpen = false">
      <div class="modal-content text-center">
        <h3 class="modal-title">📱 Connect Judge Pad</h3>
        <p class="modal-subtitle">Scan this QR code with any tablet connected to the local WiFi.</p>

        <div class="qr-container">
           <!-- Fait appel directement à notre nouvelle route Python qui génère l'image -->
           <img :src="'/api/judge-qr/'" alt="Judge QR Code" class="qr-image" />
        </div>

        <div class="manual-url-box">
          <p style="margin: 0 0 5px 0;">Or type this URL manually:</p>
          <strong>{{ serverInfo.judge_url }}</strong>
        </div>

        <div class="modal-actions" style="margin-top: 20px; display: flex; justify-content: center;">
          <button class="btn large" @click="isQrModalOpen = false">Close</button>
        </div>
      </div>
    </div>

    <!-- MANAGE COMPETITIONS MODAL -->
    <div class="modal-overlay" v-if="isManageModalOpen" @click.self="isManageModalOpen = false">
      <div class="modal-content modal-wide">
        <h3 class="modal-title">🗂️ Manage Competitions</h3>
        <p class="modal-subtitle">
          Archive competitions to hide them safely from the selector, or delete unwanted test events permanently.
        </p>

        <div class="manage-toolbar">
          <div class="manage-tabs">
            <button
              class="tab-btn"
              :class="{ active: manageFilter === 'active' }"
              @click="manageFilter = 'active'"
            >
              Active ({{ activeCompetitions.length }})
            </button>
            <button
              class="tab-btn"
              :class="{ active: manageFilter === 'archived' }"
              @click="manageFilter = 'archived'"
            >
              Archived ({{ archivedCompetitionsCount }})
            </button>
            <button
              class="tab-btn"
              :class="{ active: manageFilter === 'all' }"
              @click="manageFilter = 'all'"
            >
              All ({{ existingCompetitions.length }})
            </button>
          </div>
          <input
            v-model="manageSearch"
            type="text"
            class="manage-search-input"
            placeholder="Filter by name or date (e.g. test)..."
          />
        </div>

        <div class="manage-bulk-bar">
          <button
            class="btn small theme"
            @click="archiveSelectedCompetitions(true)"
            :disabled="selectedActiveIds.length === 0"
          >
            📦 Archive ({{ selectedActiveIds.length }})
          </button>
          <button
            class="btn small primary"
            @click="archiveSelectedCompetitions(false)"
            :disabled="selectedArchivedIds.length === 0"
          >
            📤 Unarchive ({{ selectedArchivedIds.length }})
          </button>
          <button
            class="btn small danger"
            @click="deleteSelectedCompetitions"
            :disabled="selectedActiveIds.length === 0"
          >
            🗑️ Delete ({{ selectedActiveIds.length }})
          </button>
          <span v-if="selectedArchivedIds.length > 0" class="protected-note">
            Archived competitions are protected from deletion — unarchive them first.
          </span>
        </div>

        <div v-if="manageStatusMessage" class="manage-status-banner">
          {{ manageStatusMessage }}
        </div>

        <div class="manage-table-container">
          <table class="manage-table">
            <thead>
              <tr>
                <th class="col-check">
                  <input
                    type="checkbox"
                    :checked="allFilteredSelected"
                    :disabled="filteredManageCompetitions.length === 0"
                    @change="toggleSelectAllFiltered"
                    title="Select all visible competitions"
                  />
                </th>
                <th>Date</th>
                <th>Name</th>
                <th class="col-num">Skaters</th>
                <th class="col-num">Categories</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="comp in filteredManageCompetitions" :key="comp.id">
                <td class="col-check">
                  <input
                    type="checkbox"
                    :value="comp.id"
                    v-model="selectedManageIds"
                  />
                </td>
                <td class="col-date">{{ comp.event_date }}</td>
                <td class="col-name">{{ comp.name }}</td>
                <td class="col-num">{{ comp.skater_count ?? 0 }}</td>
                <td class="col-num">{{ comp.category_count ?? 0 }}</td>
                <td>
                  <span class="status-pill" :class="comp.is_archived ? 'archived' : 'active'">
                    {{ comp.is_archived ? 'Archived' : 'Active' }}
                  </span>
                </td>
                <td class="col-actions">
                  <button
                    class="btn small primary"
                    @click="openCompetitionFromModal(comp)"
                    title="Open competition"
                  >
                    Open
                  </button>
                  <button
                    class="btn small theme"
                    @click="archiveSelectedCompetitions(!comp.is_archived, [comp.id])"
                    :title="comp.is_archived ? 'Unarchive' : 'Archive'"
                  >
                    {{ comp.is_archived ? '📤' : '📦' }}
                  </button>
                </td>
              </tr>
              <tr v-if="filteredManageCompetitions.length === 0">
                <td colspan="7" class="empty-state">No competitions match this filter.</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="modal-actions" style="margin-top: 20px; display: flex; justify-content: flex-end;">
          <button class="btn" @click="isManageModalOpen = false">Close</button>
        </div>
      </div>
    </div>

  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick, watch } from 'vue';

const isDarkMode = ref(localStorage.getItem('control_room_theme') === 'dark');

const toggleTheme = () => {
  isDarkMode.value = !isDarkMode.value;
  localStorage.setItem('control_room_theme', isDarkMode.value ? 'dark' : 'light');
  document.body.style.backgroundColor = isDarkMode.value ? '#121212' : '#f5f5f5';
};

const isLive = ref(localStorage.getItem('is_live') === 'true');
const isVotingOpen = ref(localStorage.getItem('is_voting_open') === 'true');
const competitionId = ref(parseInt(localStorage.getItem('comp_id')) || null);
const competitionName = ref(localStorage.getItem('comp_name') || '');
const competitionLogoUrl = ref(localStorage.getItem('comp_logo') || null);
const judgeCount = ref(parseInt(localStorage.getItem('judge_count')) || 3);
const maxRuns = ref(parseInt(localStorage.getItem('max_runs')) || 3);
const judgeNames = ref(JSON.parse(localStorage.getItem('judge_names') || '{}'));
const registeredSkaters = ref(JSON.parse(localStorage.getItem('skaters') || '[]'));
const liveLeaderboard = ref([]);
const exportScoreMode = ref(localStorage.getItem('export_score_mode') || 'all');
const cutThreshold = ref(parseInt(localStorage.getItem('cut_threshold')) || 0);

watch(exportScoreMode, (newVal) => {
  localStorage.setItem('export_score_mode', newVal);
});

watch(cutThreshold, (newVal) => {
  localStorage.setItem('cut_threshold', newVal);
});

const saveState = () => {
  localStorage.setItem('is_live', isLive.value);
  localStorage.setItem('is_voting_open', isVotingOpen.value);
  localStorage.setItem('comp_id', competitionId.value || '');
  localStorage.setItem('comp_name', competitionName.value);
  localStorage.setItem('judge_count', judgeCount.value);
  localStorage.setItem('max_runs', maxRuns.value);
  localStorage.setItem('skaters', JSON.stringify(registeredSkaters.value));
  localStorage.setItem('judge_names', JSON.stringify(judgeNames.value));
};

const updateLiveMeta = () => {
  saveState();
  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({
      action: "update_meta",
      max_runs: maxRuns.value,
      judge_names: judgeNames.value
    }));
  }
};

const forceResetLiveState = async () => {
  isVotingOpen.value = false;
  currentCompetitorId.value = null;
  currentSkaterName.value = '';
  receivedScores.value = {};
  finalScore.value = null;
  organizerScores.value = {};
  judgeScoreErrors.value = {};
  lastSubmittedScores.value = {};
  saveState();
  await nextTick();
};

const quitLiveMode = async () => {
  if (confirm("Are you sure you want to exit Live Mode and return to the Setup / Sandbox phase?")) {
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ action: "cancel_voting" }));
    }
    await forceResetLiveState();
    isLive.value = false;
    saveState();
  }
};

const clearSavedCompetitionState = () => {
  isLive.value = false;
  isVotingOpen.value = false;
  currentCompetitorId.value = null;
  competitionId.value = null;
  competitionName.value = '';
  competitionLogoUrl.value = null;
  registeredSkaters.value = [];
  categories.value = [];
  pools.value = [];
  liveLeaderboard.value = [];
  selectedCategoryId.value = '';
  selectedCompetitionId.value = '';
  judgeNames.value = {};

  localStorage.removeItem('comp_id');
  localStorage.removeItem('comp_name');
  localStorage.removeItem('comp_logo');
  localStorage.removeItem('skaters');
  localStorage.removeItem('leaderboard');
  localStorage.removeItem('is_live');
  localStorage.removeItem('is_voting_open');
  localStorage.removeItem('max_runs');
  localStorage.removeItem('judge_count');
  localStorage.removeItem('judge_names');
};

const closeCompetition = async () => {
  if (confirm("Are you sure you want to close the current event and return to the main menu?")) {
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ action: "close_event" }));
    } else {
      const serverIp = window.location.hostname || "127.0.0.1";
      const emergencySocket = new WebSocket(`ws://${serverIp}:8000/ws`);
      emergencySocket.onopen = () => {
        emergencySocket.send(JSON.stringify({ action: "close_event" }));
        setTimeout(() => emergencySocket.close(), 1000);
      };
    }

    clearSavedCompetitionState();
    await fetchExistingCompetitions();
  }
};

const existingCompetitions = ref([]);
const selectedCompetitionId = ref('');
const isManageModalOpen = ref(false);
const manageFilter = ref('active');
const manageSearch = ref('');
const selectedManageIds = ref([]);
const manageStatusMessage = ref('');
const eventDate = ref('');
const uploadMessage = ref('');
const newSkaterFirstName = ref('');
const newSkaterLastName = ref('');
const newSkaterCategory = ref('Open Boy');
const newSkaterNationality = ref('FRA');
const manualAddMessage = ref('');

const categories = ref([]);
const selectedCategoryId = ref('');
const selectedPhase = ref('Qualifications');
const pools = ref([]);
const newPoolName = ref('');

const genNextPhase = ref('Semi-Final');
const genTopN = ref(16);
const genPoolCount = ref(4);

const currentCompetitorId = ref(null);
const currentSkaterName = ref('');
const currentRunNumber = ref(1);
const receivedScores = ref({});
const finalScore = ref(null);

const organizerScores = ref({});
const judgeScoreErrors = ref({});
const lastSubmittedScores = ref({});
let socket = null;

const isEditModalOpen = ref(false);
const editSkaterName = ref('');
const editCompetitorId = ref(null);
const editRunNumber = ref(null);
const editScores = ref({});

const defaultManualCategories = ['U12 Boy', 'U12 Girl', 'U15 Boy', 'U15 Girl', 'Open Boy', 'Open Girl'];

const activeCompetitions = computed(() =>
  existingCompetitions.value.filter(c => !c.is_archived)
);

const archivedCompetitionsCount = computed(() =>
  existingCompetitions.value.filter(c => c.is_archived).length
);

const filteredManageCompetitions = computed(() => {
  const query = manageSearch.value.trim().toLowerCase();
  return existingCompetitions.value.filter(comp => {
    if (manageFilter.value === 'active' && comp.is_archived) return false;
    if (manageFilter.value === 'archived' && !comp.is_archived) return false;
    if (!query) return true;
    return (
      (comp.name || '').toLowerCase().includes(query) ||
      (comp.event_date || '').toLowerCase().includes(query)
    );
  });
});

const allFilteredSelected = computed(() => {
  if (filteredManageCompetitions.value.length === 0) return false;
  return filteredManageCompetitions.value.every(c =>
    selectedManageIds.value.includes(c.id)
  );
});

const selectedManageCompetitions = computed(() =>
  existingCompetitions.value.filter(c => selectedManageIds.value.includes(c.id))
);

const selectedActiveIds = computed(() =>
  selectedManageCompetitions.value.filter(c => !c.is_archived).map(c => c.id)
);

const hasInvalidOrganizerScore = computed(() =>
  Object.values(judgeScoreErrors.value).some(Boolean)
);

const hasPendingOrganizerScores = computed(() => {
  for (let i = 1; i <= judgeCount.value; i++) {
    const rawVal = organizerScores.value[i];
    if (rawVal === undefined || rawVal === null || rawVal === '') continue;
    const numericVal = Number(rawVal);
    if (
      !Number.isNaN(numericVal) &&
      numericVal >= 0 &&
      numericVal <= 100 &&
      lastSubmittedScores.value[i] !== numericVal &&
      receivedScores.value[i] !== numericVal
    ) {
      return true;
    }
  }
  return false;
});

const selectedArchivedIds = computed(() =>
  selectedManageCompetitions.value.filter(c => c.is_archived).map(c => c.id)
);

const manualCategoryOptions = computed(() => {
  if (categories.value.length > 0) {
    return categories.value.map(c => c.name);
  }
  return defaultManualCategories;
});

const unassignedSkaters = computed(() => {
  if (!selectedCategoryId.value) return [];
  const categorySkaters = registeredSkaters.value.filter(s => s.category_id === selectedCategoryId.value);
  const assignedIds = pools.value.flatMap(p => p.competitors.map(c => c.competitor_id));
  return categorySkaters.filter(s => !assignedIds.includes(s.id));
});

// ==========================================
// DRAG AND DROP INTELLIGENT (SMART GAPS & DEAD ZONE)
// ==========================================
const draggedSkater = ref(null);
const dragSourcePoolId = ref(null);
const dragOverInfo = ref({ poolId: null, index: null, position: null });

const onDragStart = (event, skater, poolId) => {
  draggedSkater.value = skater;
  dragSourcePoolId.value = poolId;
  event.dataTransfer.effectAllowed = 'move';
  setTimeout(() => { event.target.style.opacity = '0.5'; }, 0);
};

const onDragEnd = (event) => {
  event.target.style.opacity = '1';
  draggedSkater.value = null;
  dragSourcePoolId.value = null;
  dragOverInfo.value = { poolId: null, index: null, position: null };
};

const onDragLeaveGlobal = () => {
  dragOverInfo.value = { poolId: null, index: null, position: null };
};

const onDragOverSkater = (event, poolId, index) => {
  event.preventDefault(); // Indispensable pour autoriser le drop
  event.stopPropagation(); // Bloque l'event de la poule globale en arrière-plan

  const rect = event.currentTarget.getBoundingClientRect();
  const y = event.clientY - rect.top;

  // HYSTÉRÉSIS (Zone morte) : On ignore le milieu (40% central) pour une stabilité parfaite
  const threshold = rect.height * 0.30;

  if (y < threshold) {
    dragOverInfo.value = { poolId, index, position: 'top' };
  } else if (y > rect.height - threshold) {
    dragOverInfo.value = { poolId, index, position: 'bottom' };
  }
};

const onDragOverPool = (event, poolId) => {
  if (event.target.tagName.toLowerCase() === 'ul' || event.target.classList.contains('empty-list') || event.target.classList.contains('pool-card')) {
    dragOverInfo.value = { poolId, index: null, position: 'bottom' };
  }
};

const onDropSkater = async () => {
  if (!draggedSkater.value) return;

  const sourcePoolId = dragSourcePoolId.value;
  const targetPoolId = dragOverInfo.value.poolId;

  let insertIndex = 0;
  if (dragOverInfo.value.index !== null) {
      insertIndex = dragOverInfo.value.index;
      if (dragOverInfo.value.position === 'bottom') {
          insertIndex += 1;
      }
  }

  // Compensation si on descend un skateur dans sa propre poule
  if (sourcePoolId === targetPoolId && sourcePoolId !== null) {
      const tPool = pools.value.find(p => p.id === targetPoolId);
      const originalIndex = tPool.competitors.findIndex(c => (c.competitor_id || c.id) === (draggedSkater.value.competitor_id || draggedSkater.value.id));
      if (originalIndex !== -1 && originalIndex < insertIndex) {
          insertIndex -= 1;
      }
  }

  const skater = draggedSkater.value;
  const skaterId = skater.competitor_id || skater.id;

  const sId = sourcePoolId;
  const tId = targetPoolId;
  const iIdx = insertIndex;

  // Reset visuel
  draggedSkater.value = null;
  dragSourcePoolId.value = null;
  dragOverInfo.value = { poolId: null, index: null, position: null };

  // --- 1. OPTIMISTIC UPDATE (Zéro délai visuel) ---
  if (sId !== null) {
      const sPool = pools.value.find(p => p.id === sId);
      if (sPool) sPool.competitors = sPool.competitors.filter(c => (c.competitor_id || c.id) !== skaterId);
  }

  if (tId !== null) {
      const tPool = pools.value.find(p => p.id === tId);
      if (tPool) {
          const normalizedSkater = {
              competitor_id: skaterId,
              first_name: skater.first_name,
              last_name: skater.last_name,
              nationality: skater.nationality,
              start_order: 999
          };
          tPool.competitors.splice(iIdx, 0, normalizedSkater);
          tPool.competitors.forEach((c, idx) => c.start_order = idx + 1);
      }
  }

  // --- 2. BACKEND SYNC ---
  if (tId === null) {
      await fetch('/pools/unassign/', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ competitor_id: skaterId, phase: selectedPhase.value })
      });
  } else {
      if (sId !== tId) {
          await fetch('/pools/assign/', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ pool_id: tId, competitor_id: skaterId, start_order: 999 })
          });
      }
      const tPool = pools.value.find(p => p.id === tId);
      if (tPool) {
          const ids = tPool.competitors.map(c => c.competitor_id || c.id);
          await fetch('/pools/reorder/', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ pool_id: tId, competitor_ids: ids })
          });
      }
  }

  if (sId !== null && sId !== tId) {
      const sPool = pools.value.find(p => p.id === sId);
      if (sPool) {
          const ids = sPool.competitors.map(c => c.competitor_id || c.id);
          await fetch('/pools/reorder/', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ pool_id: sId, competitor_ids: ids })
          });
      }
  }

  await fetchPools();
};
// ==========================================

const autoGenerateQualifs = async () => {
  if (!competitionId.value || !selectedCategoryId.value) return;
  if (!confirm("This will overwrite existing Qualification heats and auto-distribute skaters based on their registration order. Continue?")) return;

  try {
    const response = await fetch(`/competitions/${competitionId.value}/categories/${selectedCategoryId.value}/auto-qualifications/`, {
      method: 'POST'
    });
    if (response.ok) {
      await fetchPools();
    }
  } catch (error) { console.error(error); }
};

const refreshLiveLeaderboard = async () => {
  if (!competitionId.value || !selectedCategoryId.value || !selectedPhase.value) return;
  try {
    const response = await fetch(`/competitions/${competitionId.value}/categories/${selectedCategoryId.value}/rankings/?phase=${selectedPhase.value}`);
    if (response.ok) {
      const rankings = await response.json();
      const catName = categories.value.find(c => c.id === selectedCategoryId.value)?.name || '';

      liveLeaderboard.value = rankings.map(r => ({
        id: r.competitor_id,
        name: `${r.first_name} ${r.last_name}`,
        score: r.best_score,
        run_scores: r.run_scores,
        nationality: r.nationality,
        category: catName
      }));

      if (socket && socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ action: "update_leaderboard", leaderboard: liveLeaderboard.value }));
      }
    }
  } catch (error) { console.error(error); }
};

const fetchExistingCompetitions = async () => {
  try {
    const response = await fetch('/competitions/?include_archived=true');
    if (response.ok) {
      existingCompetitions.value = await response.json();
      return true;
    }
  } catch (error) { console.error(error); }
  return false;
};

const openManageModal = async () => {
  selectedManageIds.value = [];
  manageStatusMessage.value = '';
  await fetchExistingCompetitions();
  isManageModalOpen.value = true;
};

const toggleSelectAllFiltered = () => {
  const visibleIds = filteredManageCompetitions.value.map(c => c.id);
  if (allFilteredSelected.value) {
    selectedManageIds.value = selectedManageIds.value.filter(
      id => !visibleIds.includes(id)
    );
  } else {
    const merged = new Set([...selectedManageIds.value, ...visibleIds]);
    selectedManageIds.value = Array.from(merged);
  }
};

const archiveSelectedCompetitions = async (archived, idsOverride = null) => {
  const targetIds = idsOverride
    ? idsOverride
    : (archived ? selectedActiveIds.value : selectedArchivedIds.value);
  if (targetIds.length === 0) return;

  try {
    const response = await fetch('/competitions/archive/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ competition_ids: targetIds, archived })
    });
    if (response.ok) {
      const data = await response.json();
      await fetchExistingCompetitions();
      selectedManageIds.value = selectedManageIds.value.filter(
        id => !targetIds.includes(id)
      );
      if (archived && targetIds.includes(selectedCompetitionId.value)) {
        selectedCompetitionId.value = '';
      }
      manageStatusMessage.value = archived
        ? `Archived ${data.updated_count} competition(s).`
        : `Unarchived ${data.updated_count} competition(s).`;
    } else {
      manageStatusMessage.value = `Error updating archive status: ${response.statusText}`;
    }
  } catch (error) {
    console.error(error);
    manageStatusMessage.value = `Network error: ${error.message}`;
  }
};

const deleteSelectedCompetitions = async () => {
  const targetIds = selectedActiveIds.value;
  if (targetIds.length === 0) return;

  const targetNames = selectedManageCompetitions.value
    .filter(c => !c.is_archived)
    .map(c => `• ${c.event_date} - ${c.name}`)
    .join('\n');

  const confirmed = confirm(
    `PERMANENT DELETION\n\n` +
    `Delete ${targetIds.length} competition(s) and ALL associated skaters, heats, scores, logos and exported PDF/Excel files?\n\n` +
    `${targetNames}\n\n` +
    `This action cannot be undone.`
  );
  if (!confirmed) return;

  try {
    const response = await fetch('/competitions/delete/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ competition_ids: targetIds })
    });
    if (response.ok) {
      const data = await response.json();
      await fetchExistingCompetitions();
      selectedManageIds.value = selectedManageIds.value.filter(
        id => !targetIds.includes(id)
      );
      if (targetIds.includes(selectedCompetitionId.value)) {
        selectedCompetitionId.value = '';
      }
      const parts = [`Deleted ${data.deleted_count} competition(s)`];
      if (data.removed_files) {
        parts.push(`${data.removed_files} file(s) removed`);
      }
      if (data.skipped_archived_ids && data.skipped_archived_ids.length > 0) {
        parts.push(`${data.skipped_archived_ids.length} archived skipped`);
      }
      manageStatusMessage.value = parts.join(' • ');
    } else {
      manageStatusMessage.value = `Error deleting competitions: ${response.statusText}`;
    }
  } catch (error) {
    console.error(error);
    manageStatusMessage.value = `Network error: ${error.message}`;
  }
};

const openCompetitionFromModal = async (comp) => {
  selectedCompetitionId.value = comp.id;
  isManageModalOpen.value = false;
  await loadCompetition();
};

onMounted(async () => {
  document.body.style.backgroundColor = isDarkMode.value ? '#121212' : '#f5f5f5';

  if (isLive.value && (isVotingOpen.value || currentCompetitorId.value)) {
    console.warn("Recovering from stuck state on mount...");
    await forceResetLiveState();
  }

  const loaded = await fetchExistingCompetitions();
  if (loaded && competitionId.value && !existingCompetitions.value.some(c => c.id === competitionId.value)) {
    console.warn("Saved competition ID not found in database, resetting state.");
    clearSavedCompetitionState();
  }

  if (isLive.value && competitionId.value) startLiveEvent();

  if (competitionId.value) {
    await fetchCategories();
    if (categories.value.length > 0) {
      selectedCategoryId.value = categories.value[0].id;
      await fetchPools();
    }
  }
});

const fetchLogo = async () => {
  if (!competitionId.value) return;
  try {
    const response = await fetch(`/competitions/${competitionId.value}/logo/`);
    if (response.ok) {
      const data = await response.json();
      if (data.logo_url) {
        competitionLogoUrl.value = data.logo_url + '?t=' + new Date().getTime();
        localStorage.setItem('comp_logo', competitionLogoUrl.value);
      } else {
        competitionLogoUrl.value = null;
        localStorage.removeItem('comp_logo');
      }
    }
  } catch (error) { console.error(error); }
};

const uploadLogo = async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  const formData = new FormData();
  formData.append('file', file);
  try {
    const response = await fetch(`/competitions/${competitionId.value}/logo/`, {
      method: 'POST', body: formData
    });
    if (response.ok) {
      const data = await response.json();
      competitionLogoUrl.value = data.logo_url + '?t=' + new Date().getTime();
      localStorage.setItem('comp_logo', competitionLogoUrl.value);
    }
  } catch (error) { console.error(error); }
};

const loadCompetition = async () => {
  if (!selectedCompetitionId.value) return;
  const comp = existingCompetitions.value.find(c => c.id === selectedCompetitionId.value);
  if (comp) {
    competitionId.value = comp.id;
    competitionName.value = comp.name;
    pools.value = [];
    liveLeaderboard.value = [];
    saveState();
    await fetchLogo();
    await fetchRegisteredSkaters();
    await fetchCategories();
  }
};

const createCompetition = async () => {
  if (!competitionName.value || !eventDate.value) return;
  try {
    const response = await fetch('/competitions/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: competitionName.value, event_date: eventDate.value })
    });
    if (response.ok) {
      const data = await response.json();
      competitionId.value = data.competition_id;
      pools.value = [];
      liveLeaderboard.value = [];
      saveState();
      await fetchLogo();
      await fetchRegisteredSkaters();
      await fetchCategories();
      await fetchExistingCompetitions();
    }
  } catch (error) { console.error(error); }
};

const fetchCategories = async () => {
  if (!competitionId.value) return;
  try {
    const response = await fetch(`/competitions/${competitionId.value}/categories/`);
    if (response.ok) {
      categories.value = await response.json();
      if (categories.value.length > 0 && !categories.value.some(c => c.name === newSkaterCategory.value)) {
        newSkaterCategory.value = categories.value[0].name;
      }
    }
  } catch (error) { console.error(error); }
};

const fetchPools = async () => {
  if (!competitionId.value || !selectedCategoryId.value || !selectedPhase.value) return;
  try {
    const runParam = isLive.value ? `&run_number=${currentRunNumber.value}` : '';
    const response = await fetch(`/competitions/${competitionId.value}/categories/${selectedCategoryId.value}/pools/?phase=${selectedPhase.value}${runParam}`);
    if (response.ok) {
      pools.value = await response.json();
      if (isLive.value) {
        await refreshLiveLeaderboard();
      }
    }
  } catch (error) { console.error(error); }
};

const createNewPool = async () => {
  if (!newPoolName.value || !selectedCategoryId.value) return;
  try {
    const response = await fetch('/pools/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        competition_id: competitionId.value,
        category_id: selectedCategoryId.value,
        phase: selectedPhase.value,
        name: newPoolName.value
      })
    });
    if (response.ok) {
      newPoolName.value = '';
      await fetchPools();
    }
  } catch (error) { console.error(error); }
};

const generateNextPhase = async () => {
  if (!competitionId.value || !selectedCategoryId.value) return;
  if (!confirm(`Are you sure you want to generate the ${genNextPhase.value} pools from the top ${genTopN.value} of ${selectedPhase.value}?`)) return;

  try {
    const response = await fetch(`/competitions/${competitionId.value}/categories/${selectedCategoryId.value}/generate-phase/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        current_phase: selectedPhase.value,
        next_phase: genNextPhase.value,
        top_n: genTopN.value,
        pools_count: genPoolCount.value
      })
    });
    if (response.ok) {
      alert(`Success! Generated ${genPoolCount.value} new pools for ${genNextPhase.value}.`);
      selectedPhase.value = genNextPhase.value;
      await fetchPools();
    }
  } catch (error) { console.error(error); }
};

const downloadResults = () => {
  if (!competitionId.value) {
    alert("Please create or load a competition first.");
    return;
  }
  window.location.href = `/competitions/${competitionId.value}/export-results/?score_mode=${exportScoreMode.value}`;
};

const downloadStartListPDF = () => {
  if (!competitionId.value || !selectedCategoryId.value || !selectedPhase.value) return;
  window.open(`/competitions/${competitionId.value}/categories/${selectedCategoryId.value}/export-startlist-pdf/?phase=${selectedPhase.value}`, '_blank');
};

const downloadRankingPDF = () => {
  if (!competitionId.value || !selectedCategoryId.value || !selectedPhase.value) return;
  window.open(`/competitions/${competitionId.value}/categories/${selectedCategoryId.value}/export-ranking-pdf/?phase=${selectedPhase.value}&score_mode=${exportScoreMode.value}&cut_threshold=${cutThreshold.value}`, '_blank');
};

const fetchRegisteredSkaters = async () => {
  if (!competitionId.value) return;
  try {
    const response = await fetch(`/competitions/${competitionId.value}/competitors/`);
    if (response.ok) {
      registeredSkaters.value = await response.json();
      saveState();
    }
  } catch (error) { console.error(error); }
};

const uploadExcel = async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  const formData = new FormData();
  formData.append('file', file);
  uploadMessage.value = "Importing...";
  try {
    const response = await fetch(`/competitions/${competitionId.value}/import-excel/`, {
      method: 'POST', body: formData
    });
    if (response.ok) {
      const data = await response.json();
      await fetchRegisteredSkaters();
      await fetchCategories();
      if (categories.value.length > 0 && !selectedCategoryId.value) {
        selectedCategoryId.value = categories.value[0].id;
        await fetchPools();
      }
      const parts = [`Imported ${data.imported_count} skater(s)`];
      if (data.categories_detected !== undefined) {
        parts.push(`${data.categories_detected} category/ies`);
      }
      if (data.skipped_cancelled) {
        parts.push(`${data.skipped_cancelled} cancelled skipped`);
      }
      if (data.skipped_duplicates) {
        parts.push(`${data.skipped_duplicates} duplicate(s) skipped`);
      }
      uploadMessage.value = parts.join(' • ');
    } else {
      let errorDetail = response.statusText;
      try {
        const errData = await response.json();
        if (errData.detail) errorDetail = errData.detail;
      } catch (_) {}
      uploadMessage.value = `Import error: ${errorDetail}`;
    }
  } catch (error) {
    console.error(error);
    uploadMessage.value = `Import failed: ${error.message || 'Network error'}`;
  } finally {
    event.target.value = '';
  }
};

const addSkaterManually = async () => {
  if (!newSkaterFirstName.value || !newSkaterLastName.value) return;
  try {
    const response = await fetch(`/competitions/${competitionId.value}/competitors/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        first_name: newSkaterFirstName.value,
        last_name: newSkaterLastName.value,
        category: newSkaterCategory.value,
        nationality: newSkaterNationality.value.toUpperCase()
      })
    });
    if (response.ok) {
      newSkaterFirstName.value = '';
      newSkaterLastName.value = '';
      await fetchRegisteredSkaters();
      await fetchCategories();
    }
  } catch (error) { console.error(error); }
};

const startLiveEvent = async () => {
  await forceResetLiveState();
  currentRunNumber.value = 1;
  isLive.value = true;
  saveState();
  const serverIp = window.location.hostname || "127.0.0.1";
  socket = new WebSocket(`ws://${serverIp}:8000/ws`);

  socket.onopen = () => {
    socket.send(JSON.stringify({
      action: "start_live",
      judge_count: judgeCount.value,
      max_runs: maxRuns.value,
      competition_name: competitionName.value,
      logo_url: competitionLogoUrl.value,
      judge_names: judgeNames.value
    }));
    refreshLiveLeaderboard();
  };

  socket.onmessage = async (event) => {
    try {
      const payload = JSON.parse(event.data);
      if (payload.type === 'leaderboard_updated') {
        liveLeaderboard.value = payload.leaderboard;
      }
      else if (payload.type === 'new_run') {
        if (payload.previous_scores) {
          receivedScores.value = { ...payload.previous_scores };
          lastSubmittedScores.value = { ...payload.previous_scores };
        } else {
          receivedScores.value = {};
          lastSubmittedScores.value = {};
        }
        judgeScoreErrors.value = {};
      } else if (payload.type === 'voting_opened') {
        isVotingOpen.value = true;
        saveState();
      } else if (payload.type === 'score_received') {
        receivedScores.value[payload.judge_id] = payload.score;
        lastSubmittedScores.value[payload.judge_id] = payload.score;
      } else if (payload.type === 'run_completed') {
        if (payload.is_cancelled) {
          await forceResetLiveState();
          await fetchPools();
          return;
        }

        finalScore.value = payload.final_score;
        isVotingOpen.value = false;

        if (payload.is_dns || payload.final_score < 0) {
            finalScore.value = -1.0;
        }

        await refreshLiveLeaderboard();
        await fetchPools();
      }
    } catch (error) {}
  };
  socket.onclose = () => { setTimeout(startLiveEvent, 2000); };
};

const isQrModalOpen = ref(false);
const serverInfo = ref({ ip: '', judge_url: '' });

const openQrModal = async () => {
  try {
    const res = await fetch('/api/server-info/');
    if (res.ok) {
      serverInfo.value = await res.json();
    }
  } catch(e) { console.error("Could not fetch server IP:", e); }
  isQrModalOpen.value = true;
};

const callSkater = async (skaterId, firstName, lastName, runNum) => {
  if (!socket || socket.readyState !== WebSocket.OPEN) return;

  currentRunNumber.value = runNum;

  await forceResetLiveState();

  currentCompetitorId.value = skaterId;
  currentSkaterName.value = `${firstName} ${lastName}`;

  saveState();

  const skater = registeredSkaters.value.find(s => s.id === skaterId);

  socket.send(JSON.stringify({
    action: "call_skater",
    competitor_id: skaterId,
    skater_name: currentSkaterName.value,
    category: skater ? skater.category : '',
    nationality: skater ? skater.nationality : '',
    phase: selectedPhase.value,
    run_number: currentRunNumber.value
  }));
};

const openVoting = () => {
  if (!socket || socket.readyState !== WebSocket.OPEN) return;
  isVotingOpen.value = true;
  saveState();
  socket.send(JSON.stringify({ action: "open_voting" }));
};

const markDNS = () => {
  if (!socket || socket.readyState !== WebSocket.OPEN) return;
  if (confirm(`CRITICAL ACTION: Are you sure you want to disqualify ${currentSkaterName.value} (DNS)?`)) {
    isVotingOpen.value = false;
    saveState();
    socket.send(JSON.stringify({ action: "dns_skater" }));
  }
};

const triggerPodium = async () => {
  if (!socket || socket.readyState !== WebSocket.OPEN) return;
  if (!competitionId.value || !selectedCategoryId.value) return;

  try {
    const response = await fetch(`/competitions/${competitionId.value}/categories/${selectedCategoryId.value}/global-ranking/`);
    if (response.ok) {
      const globalRanking = await response.json();
      const catName = categories.value.find(c => c.id === selectedCategoryId.value)?.name || '';

      const formattedRanking = globalRanking.map(r => ({
        id: r.competitor_id,
        name: `${r.first_name} ${r.last_name}`,
        score: r.best_score,
        run_scores: r.run_scores,
        nationality: r.nationality,
        category: catName,
        highest_phase: r.highest_phase
      }));

      socket.send(JSON.stringify({
        action: "show_podium",
        leaderboard: formattedRanking,
        category: catName
      }));
    }
  } catch (error) { console.error("Error fetching global ranking:", error); }
};

const clearScoreError = (judgeId) => {
  if (judgeScoreErrors.value[judgeId]) {
    delete judgeScoreErrors.value[judgeId];
  }
};

const submitIndividualScore = (
  judgeId,
  { focusNext = false, showAlert = false } = {}
) => {
  if (!socket || socket.readyState !== WebSocket.OPEN || !isLive.value || !isVotingOpen.value) {
    return;
  }

  const rawVal = organizerScores.value[judgeId];
  if (rawVal === undefined || rawVal === null || rawVal === '') {
    clearScoreError(judgeId);
    if (showAlert) {
      alert(`Please enter a valid score (0-100) for Judge ${judgeId}.`);
    }
    return;
  }

  const scoreToSubmit = Number(rawVal);
  if (Number.isNaN(scoreToSubmit) || scoreToSubmit < 0 || scoreToSubmit > 100) {
    judgeScoreErrors.value[judgeId] = true;
    if (showAlert) {
      alert(`Please enter a valid score (0-100) for Judge ${judgeId}.`);
    }
    return;
  }

  clearScoreError(judgeId);

  if (
    lastSubmittedScores.value[judgeId] !== scoreToSubmit &&
    receivedScores.value[judgeId] !== scoreToSubmit
  ) {
    lastSubmittedScores.value[judgeId] = scoreToSubmit;
    socket.send(JSON.stringify({
      action: 'submit_score',
      judge_id: judgeId,
      score: scoreToSubmit
    }));
  }

  if (focusNext) {
    nextTick(() => {
      const nextJudgeId = judgeId + 1;
      if (nextJudgeId <= judgeCount.value) {
        const nextInput = document.getElementById(`judge-input-${nextJudgeId}`);
        if (nextInput) {
          nextInput.focus();
          nextInput.select();
        }
      } else {
        const currentInput = document.getElementById(`judge-input-${judgeId}`);
        if (currentInput) {
          currentInput.blur();
        }
      }
    });
  }
};

const submitAllPendingScores = () => {
  for (let i = 1; i <= judgeCount.value; i++) {
    const rawVal = organizerScores.value[i];
    if (rawVal !== undefined && rawVal !== null && rawVal !== '') {
      submitIndividualScore(i, { focusNext: false, showAlert: false });
    }
  }
};

const openEditModal = async (skaterEntry, runNum) => {
  editSkaterName.value = skaterEntry.name;
  editCompetitorId.value = skaterEntry.id;
  editRunNumber.value = runNum;
  editScores.value = {};

  for(let i=1; i<=judgeCount.value; i++) { editScores.value[i] = 0.0; }

  try {
      const res = await fetch(`/competitions/${competitionId.value}/competitors/${skaterEntry.id}/scores/?phase=${selectedPhase.value}&run_number=${runNum}`);
      if (res.ok) {
          const data = await res.json();
          for (const [jId, val] of Object.entries(data)) {
              editScores.value[jId] = val;
          }
      }
  } catch(e) { console.error(e) }

  isEditModalOpen.value = true;
};

const saveEditedScores = async () => {
  try {
      const res = await fetch('/edit-score/', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
              competition_id: competitionId.value,
              category_id: selectedCategoryId.value,
              competitor_id: editCompetitorId.value,
              phase: selectedPhase.value,
              run_number: editRunNumber.value,
              scores: editScores.value
          })
      });
      if (res.ok) {
          isEditModalOpen.value = false;
          await fetchPools();
          await refreshLiveLeaderboard();
      }
  } catch(e) { console.error(e); }
};

watch(currentRunNumber, () => {
  if (isLive.value) fetchPools();
});

watch(maxRuns, () => {
  saveState();
  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({ action: "update_meta", max_runs: maxRuns.value }));
  }
});

onUnmounted(() => {
  if (socket) socket.close();
});
</script>

<style scoped>
.control-room { font-family: Arial, sans-serif; max-width: 1000px; margin: 0 auto; padding: 20px; background-color: #f5f5f5; color: #333; min-height: 100vh; transition: all 0.3s ease; }
.control-room.dark-theme { background-color: #121212; color: #e0e0e0; }
.header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }
.header-controls { display: flex; align-items: center; gap: 15px; }
.highlight-phase {
  color: #f57c00;
  font-weight: 900;
}
.btn-theme { background-color: #e0e0e0; border: none; padding: 8px 15px; border-radius: 20px; cursor: pointer; font-weight: bold; transition: background-color 0.3s; }
.btn-theme:hover { background-color: #d5d5d5; }
.live-indicator { background-color: #d32f2f; color: white; padding: 5px 15px; border-radius: 20px; font-weight: bold; animation: pulse 2s infinite; }
@keyframes pulse { 0% { opacity: 1; } 50% { opacity: 0.5; } 100% { opacity: 1; } }
.card { background: white; padding: 25px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); margin-bottom: 20px; }
.card-inner { background-color: #f9f9f9; border: 1px solid #ddd; padding: 15px; border-radius: 6px; margin-bottom: 20px; }

.live-start-options { display: flex; align-items: flex-end; gap: 20px; flex-wrap: wrap; }
.sandbox-filters, .live-context-bar { display: flex; gap: 20px; background: #e3f2fd; padding: 15px; border-radius: 8px; margin-bottom: 20px; align-items: flex-end; flex-wrap: wrap; position: relative; }
.pdf-controls { display: flex; gap: 10px; margin-left: auto; }
.btn.theme { background-color: #424242; color: white; border: 1px solid #666; }
.btn.theme:hover { background-color: #555; }

.pool-controls { display: flex; gap: 10px; margin-bottom: 20px; }
.pools-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 20px; }
.live-pools-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(450px, 1fr)); gap: 20px; }
.pool-card { background: #fff; border: 1px solid #ccc; border-radius: 6px; padding: 15px; box-shadow: 0 1px 4px rgba(0,0,0,0.05); transition: background-color 0.3s ease; }
.unassigned-pool { border: 2px dashed #ff9800; background: #fff3e0; }
.pool-card h3 { margin-top: 0; padding-bottom: 10px; border-bottom: 1px solid #eee; font-size: 1.1rem; }

.drag-instruction { font-style: italic; color: #1976d2; margin-bottom: 10px; font-size: 0.9rem; }

/* DRAG & DROP STYLES */
.draggable-item {
  cursor: grab;
  padding: 8px 10px;
  margin: 2px 0;
  border: 2px solid transparent;
  transition: all 0.15s ease;
  border-radius: 4px;
  position: relative;
  z-index: 5;
  background-color: transparent;
  background-clip: padding-box;
}
.draggable-item:hover { background-color: rgba(0,0,0,0.05); }
.draggable-item:active { cursor: grabbing; opacity: 0.5; }

.drag-over-top { border-top: 36px solid transparent !important; }
.drag-over-top::before {
  content: '↓ Drop Here ↓';
  position: absolute;
  top: -26px;
  left: 0;
  right: 0;
  height: 16px;
  background-color: #ffb74d;
  color: #d84315;
  font-size: 0.75rem;
  font-weight: bold;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  pointer-events: none;
  box-shadow: 0 2px 4px rgba(0,0,0,0.2);
}

.drag-over-bottom { border-bottom: 36px solid transparent !important; }
.drag-over-bottom::after {
  content: '↑ Drop Here ↑';
  position: absolute;
  bottom: -26px;
  left: 0;
  right: 0;
  height: 16px;
  background-color: #ffb74d;
  color: #d84315;
  font-size: 0.75rem;
  font-weight: bold;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  pointer-events: none;
  box-shadow: 0 2px 4px rgba(0,0,0,0.2);
}

.skater-assign-list { list-style: none; padding: 0; margin: 0; min-height: 50px; max-height: 280px; overflow-y: auto; }
.skater-assign-list li { display: flex; justify-content: space-between; align-items: center; font-size: 0.9rem; }
.skater-assign-list select { padding: 4px; font-size: 0.8rem; max-width: 100px; }

.auto-generate-box { background: #e8f5e9; padding: 20px; border-radius: 8px; border: 1px solid #c8e6c9; }
.horizontal { display: flex; flex-direction: row; align-items: center; gap: 10px; }
.active-skater { background-color: #fff9c4; font-weight: bold; border-left: 4px solid #fbc02d; padding-left: 5px !important; }

/* Styles pour la modale QR Code */
.text-center { text-align: center; }
.qr-container { background: white; padding: 20px; border-radius: 12px; display: inline-block; margin: 15px 0; border: 2px solid #eee; }
.qr-image { width: 250px; height: 250px; display: block; }
.manual-url-box { background: rgba(0,0,0,0.05); padding: 15px; border-radius: 8px; margin-top: 10px; }
.manual-url-box strong { font-size: 1.2rem; color: #1976d2; user-select: all; }
.dark-theme .manual-url-box { background: rgba(255,255,255,0.05); }
.dark-theme .manual-url-box strong { color: #64b5f6; }

.form-group { display: flex; flex-direction: column; gap: 10px; }
input, select { padding: 10px; font-size: 1rem; border: 1px solid #ccc; border-radius: 4px; background-color: white; color: #333; }
.btn { padding: 12px 20px; font-size: 1rem; border: none; border-radius: 4px; cursor: pointer; font-weight: bold; }
.btn.primary { background-color: #1976d2; color: white; }
.btn.warning { background-color: #f57c00; color: white; }
.btn.success { background-color: #388e3c; color: white; }
.btn.danger { background-color: #d32f2f; color: white; }
.btn.large { font-size: 1.2rem; padding: 15px; }
.btn.small { padding: 5px 10px; font-size: 0.85rem; }
.btn.wide { width: 100%; margin-top: 10px; }
.btn:disabled { background-color: #ccc; cursor: not-allowed; }
.call-buttons-group {
  display: flex;
  gap: 5px;
  flex-wrap: nowrap;
  justify-content: flex-end;
  flex-shrink: 0;
}
.call-buttons-group .btn.small {
  white-space: nowrap;
  padding: 5px 8px;
}
.success-message { color: #2e7d32; font-weight: bold; font-size: 1.2rem; margin-bottom: 20px; }
.info-message { color: #1976d2; font-style: italic; margin-top: 10px; }

.split-panel { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; margin-top: 20px; }
@media (max-width: 850px) { .split-panel { grid-template-columns: 1fr; } }
.import-box, .manual-box, .logo-box { background: #f9f9f9; padding: 15px; border-radius: 8px; border: 1px solid #ddd; display: flex; flex-direction: column; overflow: hidden; }
.input-row-small { display: flex; flex-direction: column; gap: 10px; }
.preview-container { margin-top: auto; height: 120px; width: 100%; display: flex; align-items: center; justify-content: center; background: rgba(0,0,0,0.05); border-radius: 6px; padding: 10px; box-sizing: border-box; }
.preview-logo { max-width: 100%; max-height: 100%; object-fit: contain; }

.skaters-list-container { margin-top: 20px; background: #fff; border: 1px solid #eee; padding: 15px; border-radius: 8px; clear: both; }
.skaters-list { list-style: none; padding: 0; max-height: 200px; overflow-y: auto; }
.skaters-list li { padding: 10px; border-bottom: 1px solid #eee; }
.input-row { display: flex; gap: 20px; align-items: flex-end; margin-top: 20px; }
.result-panel { margin-top: 30px; text-align: center; padding: 20px; background-color: #fff3e0; border-radius: 8px; border: 2px solid #ff9800; }
.score-display { font-size: 4rem; font-weight: bold; color: #e65100; }
.active-call-info { background: #1976d2; color: white; padding: 15px; border-radius: 8px; margin-top: 20px; }
.active-call-info h3 { margin: 0; font-size: 1.5rem; }

.skater-name-block {
  display: flex;
  align-items: center;
  gap: 8px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex-grow: 1;
  margin-right: 10px;
}
.inline-score-badge { background-color: #4caf50; color: white; padding: 2px 6px; border-radius: 4px; font-weight: bold; font-size: 0.8rem; }
.inline-score-badge.dns-badge-small { background-color: #d32f2f; }

.panel-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px; border-bottom: 2px solid #eee; padding-bottom: 10px; }
.panel-header h3 { margin: 0; }
.instruction-text { color: #1976d2; font-size: 0.9rem; font-style: italic; }

.judges-grid { display: flex; gap: 15px; }
.judge-indicator { flex: 1; display: flex; flex-direction: column; background-color: #e0e0e0; border-radius: 8px; overflow: hidden; transition: all 0.3s ease; border: 2px solid transparent; }
.judge-header { padding: 10px; text-align: center; font-weight: bold; color: #555; background-color: rgba(0,0,0,0.05); }

.judge-score-input { border: none; text-align: center; font-size: 2rem; font-weight: bold; padding: 15px 5px; width: 100%; border-radius: 0; background-color: #fff; color: #333; outline: none; transition: background-color 0.3s; }
.judge-score-input:focus { background-color: #e3f2fd; }
.judge-score-input::-webkit-outer-spin-button, .judge-score-input::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
.judge-score-input[type=number] { -moz-appearance: textfield; }

.judge-indicator.voted { background-color: #4caf50; border-color: #388e3c; }
.judge-indicator.voted .judge-header { color: #fff; background-color: rgba(0,0,0,0.1); }
.judge-indicator.voted .judge-score-input { background-color: #e8f5e9; color: #2e7d32; }
.judge-indicator.invalid-score { background-color: #d32f2f; border-color: #b71c1c; }
.judge-indicator.invalid-score .judge-header { color: #fff; background-color: rgba(0,0,0,0.12); }
.judge-indicator.invalid-score .judge-score-input { background-color: #ffebee; color: #b71c1c; }
.validate-scores-row { display: flex; justify-content: flex-end; align-items: center; gap: 12px; margin-top: 15px; flex-wrap: wrap; }
.score-error-text { color: #d32f2f; font-weight: bold; font-size: 0.9rem; margin-right: auto; }

.leaderboard-table { width: 100%; min-width: 400px; border-collapse: collapse; margin-top: 15px; }
.leaderboard-table th, .leaderboard-table td { padding: 15px; text-align: left; border-bottom: 1px solid #ccc; }
.leaderboard-table th { color: #555; text-transform: uppercase; font-size: 0.9rem; }

.run-score-cell { display: flex; align-items: center; gap: 8px; }
.edit-icon-btn { background: none; border: none; cursor: pointer; opacity: 0.3; transition: opacity 0.2s; font-size: 0.9rem; padding: 0; }
.edit-icon-btn:hover { opacity: 1; }

.modal-overlay { position: fixed; top: 0; left: 0; width: 100vw; height: 100vh; background: rgba(0,0,0,0.7); display: flex; align-items: center; justify-content: center; z-index: 1000; }
.modal-content { background: #fff; padding: 30px; border-radius: 8px; width: 400px; max-width: 90vw; box-shadow: 0 10px 30px rgba(0,0,0,0.5); }
.modal-content.modal-wide { width: 820px; max-width: 95vw; max-height: 90vh; display: flex; flex-direction: column; }
.load-actions-row { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
.archived-count-pill { background: #ff9800; color: #fff; font-size: 0.75rem; padding: 2px 8px; border-radius: 12px; margin-left: 6px; }
.manage-toolbar { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.manage-tabs { display: flex; gap: 6px; }
.tab-btn { padding: 7px 14px; border: 1px solid #ccc; background: #f5f5f5; color: #333; border-radius: 20px; cursor: pointer; font-weight: bold; font-size: 0.85rem; }
.tab-btn.active { background: #1976d2; color: #fff; border-color: #1976d2; }
.manage-search-input { flex: 1; min-width: 200px; padding: 8px 12px; font-size: 0.9rem; }
.manage-bulk-bar { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; padding: 10px; background: #f5f5f5; border-radius: 6px; margin-bottom: 10px; }
.protected-note { font-size: 0.8rem; color: #e65100; font-style: italic; margin-left: auto; }
.manage-status-banner { padding: 8px 12px; border-radius: 6px; background: #e3f2fd; color: #0d47a1; font-weight: bold; font-size: 0.9rem; margin-bottom: 10px; }
.manage-table-container { overflow-y: auto; max-height: 360px; border: 1px solid #ddd; border-radius: 6px; }
.manage-table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
.manage-table th, .manage-table td { padding: 10px; border-bottom: 1px solid #eee; text-align: left; }
.manage-table th { position: sticky; top: 0; background: #fafafa; z-index: 1; font-size: 0.8rem; text-transform: uppercase; color: #555; }
.manage-table .col-check { width: 36px; text-align: center; }
.manage-table .col-num { text-align: center; width: 90px; }
.manage-table .col-date { white-space: nowrap; }
.manage-table .col-actions { display: flex; gap: 6px; white-space: nowrap; }
.status-pill { display: inline-block; padding: 2px 8px; border-radius: 12px; font-size: 0.75rem; font-weight: bold; }
.status-pill.active { background: #e8f5e9; color: #2e7d32; }
.status-pill.archived { background: #fff3e0; color: #e65100; }
.modal-title { margin-top: 0; color: #1976d2; margin-bottom: 5px; }
.modal-subtitle { color: #666; font-style: italic; margin-bottom: 20px; }
.edit-judge-row { flex-direction: row !important; justify-content: space-between; align-items: center; border-bottom: 1px solid #eee; padding-bottom: 10px; margin-bottom: 10px; }
.edit-judge-row input { width: 100px; text-align: center; font-size: 1.2rem; font-weight: bold; }
.export-mode-select {
  padding: 8px 12px;
  border-radius: 20px;
  border: 1px solid #ccc;
  background-color: #fff;
  font-weight: bold;
  cursor: pointer;
  outline: none;
}

/* Style de la ligne de Cut dans le Live Leaderboard */
.cut-row-indicator td {
  border-top: 3px dashed #d32f2f !important;
  position: relative;
}
.cut-row-indicator td:first-child::before {
  content: '✂ CUT';
  position: absolute;
  top: -10px;
  left: -40px;
  background: #d32f2f;
  color: white;
  font-size: 0.7rem;
  font-weight: bold;
  padding: 2px 6px;
  border-radius: 10px;
}

/* Dark Theme Adjustments */
.dark-theme .card { background: #1e1e1e; box-shadow: 0 2px 8px rgba(0,0,0,0.5); }
.dark-theme .card-inner { background-color: #252525; border-color: #444; }
.dark-theme .btn-theme { background-color: #333; color: #e0e0e0; }
.dark-theme .btn-theme:hover { background-color: #444; }
.dark-theme h1, .dark-theme h2, .dark-theme h3 { color: #ffffff; }
.dark-theme input, .dark-theme select { background-color: #2c2c2c; color: #ffffff; border-color: #444; }
.dark-theme .sandbox-filters, .dark-theme .live-context-bar { background: #1a237e; }
.dark-theme .pool-card { background: #2c2c2c; border-color: #444; }
.dark-theme .unassigned-pool { border-color: #f57c00; background: #3e2723; }
.dark-theme .auto-generate-box { background: #1b5e20; border-color: #2e7d32; }
.dark-theme .active-skater { background-color: #4a401a; border-left-color: #ffd600; }
.dark-theme .import-box, .dark-theme .manual-box, .dark-theme .logo-box { background: #2c2c2c; border-color: #444; }
.dark-theme .preview-container { background: rgba(0,0,0,0.2); }
.dark-theme .skaters-list-container { background: #1e1e1e; border-color: #444; }
.dark-theme .skaters-list li { border-bottom-color: #333; color: #e0e0e0; }
.dark-theme .empty-list { color: #aaa; }
.dark-theme .drag-instruction { color: #64b5f6; }
.dark-theme .result-panel { background-color: #3e2723; border-color: #d84315; }
.dark-theme .score-display { color: #ffb74d; }

.dark-theme .draggable-item:hover { background-color: rgba(255,255,255,0.05); }
.dark-theme .drag-over-top::before, .dark-theme .drag-over-bottom::after { background-color: #f57c00; color: #fff; }

.dark-theme .panel-header { border-bottom-color: #444; }
.dark-theme .judge-indicator { background-color: #424242; }
.dark-theme .judge-header { color: #ccc; }
.dark-theme .judge-score-input { background-color: #2c2c2c; color: #fff; }
.dark-theme .judge-score-input:focus { background-color: #1a237e; }
.dark-theme .judge-indicator.voted { background-color: #388e3c; border-color: #2e7d32; }
.dark-theme .judge-indicator.voted .judge-score-input { background-color: #1b5e20; color: #a5d6a7; }
.dark-theme .judge-indicator.invalid-score { background-color: #c62828; border-color: #e53935; }
.dark-theme .judge-indicator.invalid-score .judge-score-input { background-color: #4a1c1c; color: #ffcdd2; }
.dark-theme .score-error-text { color: #ff8a80; }

.dark-theme label, .dark-theme p { color: #e0e0e0; }
.dark-theme .success-message { color: #81c784; }
.dark-theme .info-message { color: #64b5f6; }
.dark-theme .instruction-text { color: #90caf9; }
.dark-theme .leaderboard-table th { color: #aaa; }
.dark-theme .leaderboard-table td { border-bottom-color: #333; }
.dark-theme .modal-content { background: #1e1e1e; border: 1px solid #444; }
.dark-theme .tab-btn { background: #2c2c2c; color: #e0e0e0; border-color: #555; }
.dark-theme .tab-btn.active { background: #1976d2; border-color: #1976d2; color: #fff; }
.dark-theme .manage-bulk-bar { background: #252525; }
.dark-theme .protected-note { color: #ffb74d; }
.dark-theme .manage-status-banner { background: #1a237e; color: #bbdefb; }
.dark-theme .manage-table-container { border-color: #444; }
.dark-theme .manage-table th { background: #252525; color: #ccc; }
.dark-theme .manage-table td { border-bottom-color: #333; color: #e0e0e0; }
.dark-theme .status-pill.active { background: #1b5e20; color: #a5d6a7; }
.dark-theme .status-pill.archived { background: #4e342e; color: #ffcc80; }
.dark-theme .edit-judge-row { border-bottom-color: #333; }
.dark-theme .export-mode-select {
  background-color: #333;
  color: #e0e0e0;
  border-color: #444;
}
</style>