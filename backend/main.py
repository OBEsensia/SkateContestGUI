import logging
import json
import os
import re
import shutil
import sqlite3
import glob
import socket
import subprocess
import ctypes
import sys
from io import BytesIO
from fastapi.responses import StreamingResponse

try:
    import qrcode
except ImportError:
    qrcode = None

from contextlib import asynccontextmanager
from typing import Dict, List, Optional, Any, Iterator

from fastapi import (
    FastAPI,
    WebSocket,
    WebSocketDisconnect,
    HTTPException,
    Depends,
    UploadFile,
    File
)
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from db_manager import initialize_database, get_connection
from competition_manager import (
    create_competition,
    list_competitions,
    set_competitions_archived,
    delete_competitions,
    register_competitor_manually,
    import_competitors_from_excel,
    create_pool,
    assign_competitor_to_pool,
    unassign_competitor_from_phase,
    auto_generate_qualifications,
    get_pools_with_competitors,
    get_phase_ranking,
    generate_next_phase,
    export_phase_results_to_excel,
    get_global_ranking,
    export_ranking_pdf,
    export_startlist_pdf,
    CompetitorRegistration,
    ExcelImportResult,
    PoolCreateData,
    get_individual_scores,
    update_run_scores
)

import mimetypes

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR: str = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR: str = os.path.join(BASE_DIR, "uploads")
LOGOS_DIR: str = os.path.join(UPLOAD_DIR, "logos")
os.makedirs(LOGOS_DIR, exist_ok=True)

def setup_windows_firewall():
    """Vérifie et demande l'ouverture du port 8000 sur le pare-feu Windows via UAC."""
    if os.name != 'nt':
        return  # Ignore si le système n'est pas sous Windows

    rule_name = "Skate Contest Control Room (Port 8000)"

    # On vérifie discrètement si la règle existe déjà
    check_cmd = f'netsh advfirewall firewall show rule name="{rule_name}"'
    result = subprocess.run(check_cmd, capture_output=True, text=True, shell=True)

    # Si la commande échoue ou que la règle n'est pas trouvée, on demande sa création
    if "No rules match" in result.stdout or result.returncode != 0:
        logger.info(f"Firewall rule missing. Prompting Windows UAC for '{rule_name}'...")

        # Commande de création de la règle
        add_cmd = f'netsh advfirewall firewall add rule name="{rule_name}" dir=in action=allow protocol=TCP localport=8000 profile=any'

        # Exécution en tant qu'Administrateur (Déclenche le pop-up Windows "Voulez-vous autoriser...")
        # L'argument '0' permet de cacher l'invite de commande noire qui s'exécute en arrière-plan
        ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", "cmd.exe", f"/c {add_cmd}", None, 0)

        if ret > 32:
            logger.info("Windows Firewall port 8000 configured successfully.")
        else:
            logger.warning("UAC prompt declined or firewall configuration failed.")
    else:
        logger.info("Windows Firewall rule already exists. Port 8000 is open.")



@asynccontextmanager
async def lifespan(fastapi_app: FastAPI):
    logger.info("Starting up server, initializing database schema...")
    initialize_database()
    setup_windows_firewall()
    yield
    logger.info("Shutting down server...")


app = FastAPI(lifespan=lifespan)

app.mount("/logos", StaticFiles(directory=LOGOS_DIR), name="logos")


def get_db_connection() -> Iterator[sqlite3.Connection]:
    connection = get_connection()
    try:
        yield connection
    finally:
        connection.close()


class CompetitionCreate(BaseModel):
    name: str
    event_date: str


class CompetitorCreate(BaseModel):
    first_name: str
    last_name: str
    category: str
    nationality: str


class PoolCreate(BaseModel):
    competition_id: int
    category_id: int
    phase: str
    name: str


class PoolAssign(BaseModel):
    pool_id: int
    competitor_id: int
    start_order: int


class PoolUnassign(BaseModel):
    competitor_id: int
    phase: str


class GeneratePhaseRequest(BaseModel):
    current_phase: str
    next_phase: str
    top_n: int
    pools_count: int


class EditScoreRequest(BaseModel):
    competition_id: int
    category_id: int
    competitor_id: int
    phase: str
    run_number: int
    scores: Dict[int, float]


class ReorderPoolRequest(BaseModel):
    pool_id: int
    competitor_ids: List[int]


class CompetitionArchiveRequest(BaseModel):
    competition_ids: List[int]
    archived: bool


class CompetitionDeleteRequest(BaseModel):
    competition_ids: List[int]


@app.post("/competitions/")
def create_new_competition(
        competition_data: CompetitionCreate,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> Dict[str, int]:
    try:
        competition_id = create_competition(
            db_conn,
            competition_name=competition_data.name,
            date_str=competition_data.event_date
        )
        return {"competition_id": competition_id}
    except Exception as error:
        logger.error(f"Error creating competition: {error}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/competitions/")
def get_all_competitions(
        include_archived: bool = False,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> List[Dict[str, Any]]:
    try:
        return list_competitions(db_conn, include_archived=include_archived)
    except sqlite3.Error as error:
        logger.error(f"Error fetching competitions: {error}")
        raise HTTPException(status_code=500, detail="Database error")


@app.post("/competitions/archive/")
def archive_competitions_endpoint(
        request_data: CompetitionArchiveRequest,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> Dict[str, Any]:
    try:
        updated_count = set_competitions_archived(
            db_conn,
            request_data.competition_ids,
            request_data.archived,
        )
        return {
            "updated_count": updated_count,
            "archived": request_data.archived,
        }
    except sqlite3.Error as error:
        logger.error(f"Error updating competition archive state: {error}")
        raise HTTPException(status_code=500, detail="Database error")


@app.post("/competitions/delete/")
def delete_competitions_endpoint(
        request_data: CompetitionDeleteRequest,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> Dict[str, Any]:
    try:
        result = delete_competitions(
            db_conn,
            request_data.competition_ids,
            LOGOS_DIR,
            BASE_DIR,
        )
        return {
            "deleted_ids": result.deleted_ids,
            "deleted_count": len(result.deleted_ids),
            "skipped_archived_ids": result.skipped_archived_ids,
            "removed_files": result.removed_files,
        }
    except sqlite3.Error as error:
        logger.error(f"Error deleting competitions: {error}")
        raise HTTPException(status_code=500, detail="Database error")


@app.get("/competitions/{competition_id}/categories/")
def get_categories(
        competition_id: int,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> List[Dict[str, Any]]:
    try:
        cursor = db_conn.cursor()
        cursor.execute(
            "SELECT id, name FROM category WHERE competition_id = ? ORDER BY name ASC",
            (competition_id,)
        )
        rows = cursor.fetchall()
        return [{"id": r[0], "name": r[1]} for r in rows]
    except Exception as error:
        logger.error(f"Error fetching categories: {error}")
        raise HTTPException(status_code=500, detail="Database error")


@app.post("/competitions/{competition_id}/competitors/")
def register_competitor(
        competition_id: int,
        competitor_data: CompetitorCreate,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> Dict[str, int]:
    registration = CompetitorRegistration(
        competition_id=competition_id,
        first_name=competitor_data.first_name,
        last_name=competitor_data.last_name,
        category=competitor_data.category,
        nationality=competitor_data.nationality
    )
    try:
        competitor_id = register_competitor_manually(db_conn, registration)
        return {"competitor_id": competitor_id}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post("/competitions/{competition_id}/import-excel/")
def upload_competitors_excel(
        competition_id: int,
        file: UploadFile = File(...),
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> Dict[str, int]:
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Invalid file format.")

    safe_filename = os.path.basename(file.filename)
    temp_file_path = os.path.join(BASE_DIR, f"temp_{safe_filename}")
    try:
        with open(temp_file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        result: ExcelImportResult = import_competitors_from_excel(
            db_conn,
            file_path=temp_file_path,
            competition_id=competition_id
        )
        return {
            "imported_count": result.imported_count,
            "skipped_cancelled": result.skipped_cancelled,
            "skipped_duplicates": result.skipped_duplicates,
            "categories_detected": result.categories_detected
        }
    except KeyError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    finally:
        if os.path.exists(temp_file_path):
            os.remove(temp_file_path)


@app.post("/competitions/{competition_id}/logo/")
def upload_logo(
        competition_id: int,
        file: UploadFile = File(...)
) -> Dict[str, str]:
    for existing in glob.glob(os.path.join(LOGOS_DIR, f"comp_{competition_id}_logo.*")):
        try:
            os.remove(existing)
        except OSError:
            pass

    ext = file.filename.split('.')[-1]
    filename = f"comp_{competition_id}_logo.{ext}"
    filepath = os.path.join(LOGOS_DIR, filename)

    with open(filepath, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    return {"logo_url": f"/logos/{filename}"}


@app.get("/competitions/{competition_id}/logo/")
def get_logo(competition_id: int) -> Dict[str, Optional[str]]:
    files = glob.glob(os.path.join(LOGOS_DIR, f"comp_{competition_id}_logo.*"))
    if files:
        filename = os.path.basename(files[0])
        return {"logo_url": f"/logos/{filename}"}
    return {"logo_url": None}


@app.get("/competitions/{competition_id}/competitors/")
def get_competitors_for_competition(
        competition_id: int,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> List[Dict[str, Any]]:
    try:
        cursor = db_conn.cursor()
        cursor.execute(
            """
            SELECT c.id, c.first_name, c.last_name, cat.name as category, cat.id as category_id, c.nationality 
            FROM competitor c
            JOIN category cat ON c.category_id = cat.id
            WHERE c.competition_id = ? 
            ORDER BY cat.name ASC, c.last_name ASC
            """,
            (competition_id,)
        )
        rows = cursor.fetchall()
        return [
            {
                "id": r[0],
                "first_name": r[1],
                "last_name": r[2],
                "category": r[3],
                "category_id": r[4],
                "nationality": r[5]
            } for r in rows
        ]
    except Exception as error:
        logger.error(f"Error fetching competitors: {error}")
        raise HTTPException(status_code=500, detail="Database error")


@app.post("/pools/")
def create_new_pool(
        pool_data: PoolCreate,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> Dict[str, int]:
    try:
        data = PoolCreateData(
            competition_id=pool_data.competition_id,
            category_id=pool_data.category_id,
            phase=pool_data.phase,
            name=pool_data.name
        )
        pool_id = create_pool(db_conn, data)
        return {"pool_id": pool_id}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post("/pools/reorder/")
def reorder_pool_endpoint(
        req: ReorderPoolRequest,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> Dict[str, str]:
    cursor = db_conn.cursor()
    for index, comp_id in enumerate(req.competitor_ids, start=1):
        cursor.execute("""
            UPDATE pool_competitor
            SET start_order = ?
            WHERE pool_id = ? AND competitor_id = ?
        """, (index, req.pool_id, comp_id))
    db_conn.commit()
    return {"status": "success"}


@app.post("/pools/assign/")
def assign_skater_to_pool(
        assign_data: PoolAssign,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> Dict[str, str]:
    try:
        assign_competitor_to_pool(
            db_conn,
            pool_id=assign_data.pool_id,
            competitor_id=assign_data.competitor_id,
            start_order=assign_data.start_order
        )
        return {"status": "success"}
    except Exception as error:
        logger.error(f"Error assigning skater to pool: {error}")
        raise HTTPException(status_code=500, detail="Database error")


@app.post("/pools/unassign/")
def unassign_skater_from_pool(
        unassign_data: PoolUnassign,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> Dict[str, str]:
    try:
        unassign_competitor_from_phase(
            db_conn,
            competitor_id=unassign_data.competitor_id,
            phase=unassign_data.phase
        )
        return {"status": "success"}
    except Exception as error:
        logger.error(f"Error unassigning skater: {error}")
        raise HTTPException(status_code=500, detail="Database error")


@app.post("/competitions/{competition_id}/categories/{category_id}/auto-qualifications/")
def generate_auto_qualifications(
        competition_id: int,
        category_id: int,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> Dict[str, int]:
    try:
        pools_created = auto_generate_qualifications(db_conn, competition_id, category_id)
        return {"pools_created": pools_created}
    except Exception as error:
        logger.error(f"Error auto generating qualifs: {error}")
        raise HTTPException(status_code=500, detail="Database error")


@app.get("/competitions/{competition_id}/categories/{category_id}/pools/")
def get_pools_for_category(
        competition_id: int,
        category_id: int,
        phase: str,
        run_number: Optional[int] = None,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> List[Dict[str, Any]]:
    try:
        return get_pools_with_competitors(db_conn, competition_id, category_id, phase, run_number)
    except Exception as error:
        logger.error(f"Error fetching pools: {error}")
        raise HTTPException(status_code=500, detail="Database error")


@app.get("/competitions/{competition_id}/categories/{category_id}/rankings/")
def get_rankings(
        competition_id: int,
        category_id: int,
        phase: str,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> List[Dict[str, Any]]:
    try:
        return get_phase_ranking(db_conn, competition_id, category_id, phase)
    except Exception as error:
        logger.error(f"Error fetching rankings: {error}")
        raise HTTPException(status_code=500, detail="Database error")


@app.get("/competitions/{competition_id}/categories/{category_id}/global-ranking/")
def get_global_rankings(
        competition_id: int,
        category_id: int,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> List[Dict[str, Any]]:
    try:
        return get_global_ranking(db_conn, competition_id, category_id)
    except Exception as error:
        logger.error(f"Error fetching global rankings: {error}")
        raise HTTPException(status_code=500, detail="Database error")


@app.post("/competitions/{competition_id}/categories/{category_id}/generate-phase/")
def generate_phase(
        competition_id: int,
        category_id: int,
        request_data: GeneratePhaseRequest,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> Dict[str, Any]:
    try:
        pool_ids = generate_next_phase(
            db_connection=db_conn,
            competition_id=competition_id,
            category_id=category_id,
            current_phase=request_data.current_phase,
            next_phase=request_data.next_phase,
            top_n=request_data.top_n,
            pools_count=request_data.pools_count
        )
        return {"status": "success", "generated_pools": len(pool_ids)}
    except Exception as error:
        logger.error(f"Error generating phase: {error}")
        raise HTTPException(status_code=500, detail="Database error")


@app.get("/competitions/{competition_id}/export-results/")
def export_results(
        competition_id: int,
        score_mode: str = "all",
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> FileResponse:
    try:
        file_path = os.path.join(
            BASE_DIR, f"export_competition_{competition_id}.xlsx"
        )
        export_phase_results_to_excel(db_conn, competition_id, file_path, score_mode)
        return FileResponse(
            path=file_path,
            filename=f"Skate_Contest_Results_{competition_id}.xlsx",
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
    except Exception as error:
        logger.error(f"Error exporting results: {error}")
        raise HTTPException(status_code=500, detail="Internal server error")


# Génération du PDF des Classements (A4)
@app.get("/competitions/{competition_id}/categories/{category_id}/export-ranking-pdf/")
def export_ranking_pdf_endpoint(
        competition_id: int,
        category_id: int,
        phase: str,
        score_mode: str = "all",
        cut_threshold: int = 0,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> FileResponse:
    try:
        file_path = os.path.join(
            BASE_DIR, f"ranking_{competition_id}_{category_id}_{phase}.pdf"
        )
        export_ranking_pdf(db_conn, competition_id, category_id, phase, file_path, LOGOS_DIR, score_mode, cut_threshold)
        return FileResponse(
            path=file_path,
            filename=f"Ranking_{phase}.pdf",
            media_type="application/pdf"
        )
    except Exception as error:
        logger.error(f"Error exporting PDF: {error}")
        raise HTTPException(status_code=500, detail="Internal server error")


def _sanitize_filename_part(value: str) -> str:
    """Sanitize a string for safe inclusion in a downloaded filename."""
    cleaned = "".join(
        ch for ch in value if ord(ch) <= 0xFFFF and ord(ch) >= 32
    )
    cleaned = re.sub(r"\s*-\s*", "-", cleaned.strip())
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", cleaned)
    cleaned = re.sub(r"\s+", "_", cleaned)
    return re.sub(r"_+", "_", cleaned).strip("_")


# Génération du PDF des Ordres de Passage (A4)
@app.get("/competitions/{competition_id}/categories/{category_id}/export-startlist-pdf/")
def export_startlist_pdf_endpoint(
        competition_id: int,
        category_id: int,
        phase: str,
        db_conn: sqlite3.Connection = Depends(get_db_connection)
) -> FileResponse:
    try:
        file_path = os.path.join(
            BASE_DIR, f"startlist_{competition_id}_{category_id}_{phase}.pdf"
        )
        export_startlist_pdf(db_conn, competition_id, category_id, phase, file_path, LOGOS_DIR)

        cursor = db_conn.cursor()
        cursor.execute("SELECT name FROM category WHERE id = ?", (category_id,))
        cat_row = cursor.fetchone()
        safe_category = (
            _sanitize_filename_part(cat_row[0]) if cat_row and cat_row[0] else ""
        )
        safe_phase = _sanitize_filename_part(phase) or phase
        download_name = (
            f"StartList_{safe_category}_{safe_phase}.pdf"
            if safe_category
            else f"StartList_{safe_phase}.pdf"
        )

        return FileResponse(
            path=file_path,
            filename=download_name,
            media_type="application/pdf"
        )
    except Exception as error:
        logger.error(f"Error exporting PDF: {error}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/competitions/{competition_id}/competitors/{competitor_id}/scores/")
def api_get_scores(competitor_id: int, phase: str, run_number: int,
                   db_conn: sqlite3.Connection = Depends(get_db_connection)):
    return get_individual_scores(db_conn, competitor_id, phase, run_number)


@app.post("/edit-score/")
async def api_edit_score(req: EditScoreRequest):
    # Ouvrir la connexion manuellement dans le thread de l'event loop
    db_conn = get_connection()
    try:
        update_run_scores(db_conn, req.competitor_id, req.phase, req.run_number, req.scores)

        # Forcer la MAJ de l'écran public silencieusement
        ranking = get_phase_ranking(db_conn, req.competition_id, req.category_id, req.phase)
        cursor = db_conn.cursor()
        cursor.execute("SELECT name FROM category WHERE id=?", (req.category_id,))
        cat_row = cursor.fetchone()
        cat_name = cat_row[0] if cat_row else ""

        formatted_ranking = [{
            "id": r["competitor_id"],
            "name": f"{r['first_name']} {r['last_name']}",
            "score": r["best_score"],
            "run_scores": r["run_scores"],
            "nationality": r["nationality"],
            "category": cat_name
        } for r in ranking]

        await global_manager.broadcast_json({"type": "leaderboard_updated", "leaderboard": formatted_ranking})
        return {"status": "success"}
    finally:
        db_conn.close()


def get_local_ip() -> str:
    """Détecte l'adresse IP de la machine sur le réseau local Wi-Fi/Ethernet."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Tente une connexion (n'envoie rien) pour forcer l'OS à révéler l'IP locale utilisée
        s.connect(('10.255.255.255', 1))
        ip = s.getsockname()[0]
    except Exception:
        ip = '127.0.0.1'
    finally:
        s.close()
    return ip


@app.get("/api/server-info/")
def get_server_info():
    ip = get_local_ip()
    return {
        "ip": ip,
        "judge_url": f"http://{ip}:8000/#/judge",
        "public_url": f"http://{ip}:8000/#/board"
    }


@app.get("/api/judge-qr/")
def get_judge_qr():
    if not qrcode:
        raise HTTPException(status_code=501, detail="qrcode library missing. Run: pip install qrcode[pil]")

    ip = get_local_ip()
    url = f"http://{ip}:8000/#/judge"

    qr = qrcode.QRCode(version=1, box_size=10, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return StreamingResponse(buf, media_type="image/png")


class ConnectionManager:
    def __init__(self) -> None:
        self.active_connections: List[WebSocket] = []
        self.cached_meta: Dict[str, Any] = {}
        self.cached_run: Dict[str, Any] = {}
        self.cached_voting: Dict[str, Any] = {}
        self.cached_podium: Dict[str, Any] = {}
        self.cached_leaderboard: Dict[str, Any] = {}
        self.received_scores: Dict[int, float] = {}
        self.history_scores: Dict[str, Dict[int, float]] = {}

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.append(websocket)

        if self.cached_meta:
            await websocket.send_json(self.cached_meta)
        if self.cached_leaderboard:
            await websocket.send_json(self.cached_leaderboard)
        if self.cached_podium:
            await websocket.send_json(self.cached_podium)
        elif self.cached_run:
            await websocket.send_json(self.cached_run)
            if self.cached_voting:
                await websocket.send_json(self.cached_voting)

    def disconnect(self, websocket: WebSocket) -> None:
        self.active_connections.remove(websocket)

    async def broadcast_json(self, message: Dict[str, Any]) -> None:
        msg_type = message.get("type")

        if msg_type == "board_meta":
            self.cached_meta = message
        elif msg_type == "new_run":
            self.cached_run = message
            self.cached_voting = {}
            self.cached_podium = {}
        elif msg_type == "voting_opened":
            self.cached_voting = message
        elif msg_type == "podium_mode":
            self.cached_podium = message
        elif msg_type == "leaderboard_updated":
            self.cached_leaderboard = message

        for connection in self.active_connections:
            await connection.send_json(message)


global_manager = ConnectionManager()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await global_manager.connect(websocket)

    await websocket.send_json({
        "type": "board_meta",
        "competition_name": getattr(global_manager, "competition_name", "SKATE CONTEST"),
        "judge_count": getattr(global_manager, "judge_count", 5),
        "max_runs": getattr(global_manager, "max_runs", 3),
        "logo_url": getattr(global_manager, "logo_url", None),
        "judge_names": getattr(global_manager, "judge_names", {})
    })

    try:
        while True:
            data = await websocket.receive_json()
            action = data.get("action")

            if action == "start_live":
                global_manager.judge_count = data.get("judge_count", 3)
                global_manager.max_runs = data.get("max_runs", 3)
                global_manager.competition_name = data.get("competition_name", "SKATE CONTEST")
                global_manager.logo_url = data.get("logo_url")
                global_manager.judge_names = data.get("judge_names", {})
                await global_manager.broadcast_json({
                    "type": "board_meta",
                    "competition_name": global_manager.competition_name,
                    "judge_count": global_manager.judge_count,
                    "max_runs": global_manager.max_runs,
                    "logo_url": global_manager.logo_url,
                    "judge_names": global_manager.judge_names
                })

            elif action == "update_meta":
                if "max_runs" in data:
                    global_manager.max_runs = data["max_runs"]
                if "judge_names" in data:
                    global_manager.judge_names = data["judge_names"]
                await global_manager.broadcast_json({
                    "type": "board_meta",
                    "competition_name": getattr(global_manager, "competition_name", "SKATE CONTEST"),
                    "judge_count": getattr(global_manager, "judge_count", 3),
                    "max_runs": getattr(global_manager, "max_runs", 3),
                    "logo_url": getattr(global_manager, "logo_url", None),
                    "judge_names": getattr(global_manager, "judge_names", {})
                })

            elif action == "call_skater":
                global_manager.received_scores = {}
                run_key = f"{data.get('competitor_id')}_{data.get('phase')}_{data.get('run_number')}"
                previous_scores = global_manager.history_scores.get(run_key, {})

                global_manager.cached_run = {
                    "competitor_id": data.get("competitor_id"),
                    "phase": data.get("phase", "Qualifications"),
                    "run_number": data.get("run_number")
                }

                await global_manager.broadcast_json({
                    "type": "new_run",
                    "competitor_id": data.get("competitor_id"),
                    "skater_name": data.get("skater_name", ""),
                    "category": data.get("category", ""),
                    "nationality": data.get("nationality", ""),
                    "phase": data.get("phase", "Qualifications"),
                    "run_number": data.get("run_number"),
                    "previous_scores": previous_scores
                })

            elif action == "open_voting":
                await global_manager.broadcast_json({
                    "type": "voting_opened"
                })

            elif action == "cancel_voting":
                global_manager.received_scores = {}
                global_manager.cached_voting = {}
                await global_manager.broadcast_json({
                    "type": "run_completed",
                    "final_score": None,
                    "is_dns": False,
                    "is_cancelled": True
                })

            elif action == "dns_skater":
                global_manager.received_scores = {}
                run_key = f"{global_manager.cached_run.get('competitor_id')}_{global_manager.cached_run.get('phase')}_{global_manager.cached_run.get('run_number')}"
                global_manager.history_scores[run_key] = {}

                db_conn = get_connection()
                cursor = db_conn.cursor()
                cursor.execute("""
                                    INSERT INTO run (competitor_id, phase, run_number, final_score) 
                                    VALUES (?, ?, ?, ?)
                                    ON CONFLICT(competitor_id, phase, run_number) DO UPDATE SET final_score=excluded.final_score
                                """, (
                global_manager.cached_run.get("competitor_id"), global_manager.cached_run.get("phase"),
                global_manager.cached_run.get("run_number"), -1.0))
                db_conn.commit()
                db_conn.close()

                await global_manager.broadcast_json({
                    "type": "run_completed",
                    "final_score": -1.0,
                    "is_dns": True
                })

            elif action == "show_podium":
                await global_manager.broadcast_json({
                    "type": "podium_mode",
                    "leaderboard": data.get("leaderboard", []),
                    "category": data.get("category", "")
                })

            elif action == "submit_score":
                judge_id = data.get("judge_id")
                score = data.get("score")

                global_manager.received_scores[judge_id] = score

                run_key = f"{global_manager.cached_run.get('competitor_id')}_{global_manager.cached_run.get('phase')}_{global_manager.cached_run.get('run_number')}"
                if run_key not in global_manager.history_scores:
                    global_manager.history_scores[run_key] = {}
                global_manager.history_scores[run_key][judge_id] = score

                await global_manager.broadcast_json({
                    "type": "score_received",
                    "judge_id": judge_id,
                    "score": score
                })

                current_judge_count = getattr(global_manager, "judge_count", 3)
                if len(global_manager.received_scores) >= current_judge_count:
                    final_score = sum(global_manager.received_scores.values()) / current_judge_count

                    db_conn = get_connection()
                    cursor = db_conn.cursor()
                    comp_id = global_manager.cached_run.get("competitor_id")
                    phase = global_manager.cached_run.get("phase")
                    run_num = global_manager.cached_run.get("run_number")

                    # 1. Sauvegarde du run
                    cursor.execute("""
                                            INSERT INTO run (competitor_id, phase, run_number, final_score) 
                                            VALUES (?, ?, ?, ?)
                                            ON CONFLICT(competitor_id, phase, run_number) DO UPDATE SET final_score=excluded.final_score
                                        """, (comp_id, phase, run_num, final_score))

                    cursor.execute("SELECT id FROM run WHERE competitor_id=? AND phase=? AND run_number=?",
                                   (comp_id, phase, run_num))
                    run_id = cursor.fetchone()[0]

                    # 2. SAUVEGARDE DES NOTES INDIVIDUELLES
                    for j_id, s_val in global_manager.received_scores.items():
                        cursor.execute("""
                                                INSERT INTO score (run_id, judge_id, score_value)
                                                VALUES (?, ?, ?)
                                                ON CONFLICT(run_id, judge_id) DO UPDATE SET score_value=excluded.score_value
                                            """, (run_id, int(j_id), float(s_val)))
                    db_conn.commit()
                    db_conn.close()

                    await global_manager.broadcast_json({
                        "type": "run_completed",
                        "final_score": final_score,
                        "is_dns": False
                    })

            elif action == "update_leaderboard":
                await global_manager.broadcast_json({
                    "type": "leaderboard_updated",
                    "leaderboard": data.get("leaderboard", [])
                })

            elif action == "close_event":
                global_manager.cached_meta = {}
                global_manager.cached_run = {}
                global_manager.cached_voting = {}
                global_manager.cached_podium = {}
                global_manager.cached_leaderboard = {}
                global_manager.received_scores = {}
                global_manager.history_scores = {}

                await global_manager.broadcast_json({
                    "type": "board_reset"
                })

    except WebSocketDisconnect:
        global_manager.disconnect(websocket)
    except Exception as error:
        logger.error(f"Error in WebSocket loop: {error}")


STATIC_DIR = os.path.join(BASE_DIR, "static")
if os.path.exists(STATIC_DIR) and os.path.isdir(STATIC_DIR):
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
