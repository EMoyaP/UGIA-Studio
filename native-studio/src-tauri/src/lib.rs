use serde_json::Value;
use tauri::Manager;
use tauri_plugin_dialog::DialogExt;

fn allowed(path: &str, method: &str) -> bool {
    let path = path.split('?').next().unwrap_or(path);
    match method {
        "GET" => matches!(path,
            "/api/status" | "/api/performance" | "/api/models/catalog" |
            "/api/workspaces" | "/api/workspaces/recents" | "/api/agent/projects" |
            "/api/runtime/status" | "/api/chats" | "/api/projects" | "/api/image/latest" | "/api/image/queue" | "/api/orchestrator" | "/api/orchestrator/connections"
        ) || path.starts_with("/api/chats/") || path.starts_with("/api/image/jobs/"),
        "POST" => matches!(path,
            "/api/runtime/mode" | "/api/chats" | "/api/message" | "/api/delete-chat" | "/api/rename-chat" | "/api/agent/start" |
            "/api/agent/step" | "/api/agent/status" | "/api/agent/decide" |
            "/api/agent/cancel" | "/api/agent/create-project" | "/api/agent/rename-project" | "/api/agent/delete-project" | "/api/studio-chat/start" | "/api/codex-agent/status" | "/api/codex-agent/approve" | "/api/codex-agent/cancel" | "/api/image/generate" | "/api/image/edit" | "/api/image/analyze-edit" | "/api/runtime/force-close" | "/api/editor/close" | "/api/workspaces/pick"
        ),
        _ => false,
    }
}

#[tauri::command]
async fn studio_api(path: String, method: String, body: Option<Value>) -> Result<Value, String> {
    if !path.starts_with('/') || path.contains("..") || path.contains('#') || !allowed(&path, &method) {
        return Err("Ruta local no permitida".into());
    }
    let client = reqwest::Client::builder()
        .timeout(std::time::Duration::from_secs(240))
        .build().map_err(|e| e.to_string())?;
    let url = format!("http://127.0.0.1:8765{path}");
    let mut request = match method.as_str() {
        "GET" => client.get(url),
        "POST" => client.post(url),
        _ => return Err("Método local no permitido".into()),
    }.header("Host", "127.0.0.1:8765").header("Origin", "http://127.0.0.1:8765");
    if method == "POST" {
        request = request.header("Content-Type", "application/json")
            .json(&body.unwrap_or(Value::Object(Default::default())));
    }
    let response = request.send().await.map_err(|e| format!("Studio local no responde: {e}"))?;
    let status = response.status();
    let bytes = response.bytes().await.map_err(|e| e.to_string())?;
    let payload: Value = serde_json::from_slice(&bytes).unwrap_or_else(|_| {
        Value::String(String::from_utf8_lossy(&bytes).into_owned())
    });
    if !status.is_success() {
        let detail = payload.get("error").and_then(Value::as_str).unwrap_or("Error del servicio local");
        return Err(format!("{detail} (HTTP {})", status.as_u16()));
    }
    Ok(payload)
}

#[tauri::command]
async fn save_generated_image(app: tauri::AppHandle, filename: String) -> Result<bool, String> {
    if filename.len() > 204 || !filename.to_ascii_lowercase().ends_with(".png") ||
        !filename.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'.' || b == b'_' || b == b'-') {
        return Err("Nombre de imagen no válido".into());
    }
    let Some(destination) = app.dialog().file()
        .set_title("Guardar imagen generada")
        .set_file_name(&filename)
        .add_filter("Imagen PNG", &["png"])
        .blocking_save_file() else { return Ok(false) };
    let destination = destination.into_path().map_err(|e| e.to_string())?;
    let client = reqwest::Client::builder().timeout(std::time::Duration::from_secs(30))
        .build().map_err(|e| e.to_string())?;
    let response = client.get(format!("http://127.0.0.1:8765/api/image/files/{filename}"))
        .header("Host", "127.0.0.1:8765").send().await.map_err(|e| e.to_string())?;
    if !response.status().is_success() { return Err("No se pudo leer el PNG local".into()); }
    let bytes = response.bytes().await.map_err(|e| e.to_string())?;
    if bytes.len() < 24 || bytes.len() > 128 * 1024 * 1024 || &bytes[..8] != b"\x89PNG\r\n\x1a\n" {
        return Err("El archivo de imagen no es un PNG válido o supera 128 MiB".into());
    }
    std::fs::write(destination, bytes).map_err(|e| format!("No se pudo guardar la imagen: {e}"))?;
    Ok(true)
}

#[tauri::command]
fn open_workspace_folder(project: String, label: Option<String>) -> Result<(), String> {
    let runtime_root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .ancestors().nth(3).ok_or("No se pudo localizar el directorio de UG.IA Studio")?;
    let workspace_root = runtime_root.join("workspaces").canonicalize()
        .map_err(|e| format!("No se puede localizar workspaces: {e}"))?;
    let custom = label.as_deref().map(|p| std::path::Path::new(p).is_absolute()).unwrap_or(false);
    let candidate = if custom {
        std::path::PathBuf::from(label.unwrap())
    } else if project == "." {
        workspace_root.clone()
    } else {
        let safe_id = std::path::Path::new(&project);
        if safe_id.components().count() != 1 || project == ".." || project.contains(':') {
            return Err("Identificador de workspace no válido".into());
        }
        workspace_root.join(safe_id)
    };
    let candidate = candidate.canonicalize().map_err(|e| e.to_string())?;
    if !candidate.is_dir() || (!candidate.starts_with(&workspace_root) && !custom) {
        return Err("La carpeta de workspace no está disponible".into());
    }
    std::process::Command::new("explorer.exe").arg(candidate).spawn()
        .map(|_| ()).map_err(|e| e.to_string())
}

#[tauri::command]
fn close_studio_window(app: tauri::AppHandle) -> Result<(), String> {
    app.get_webview_window("main")
        .ok_or_else(|| "No se encontró la ventana principal de Studio".to_string())?
        .destroy()
        .map_err(|error| error.to_string())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_dialog::init())
        .invoke_handler(tauri::generate_handler![studio_api, open_workspace_folder, save_generated_image, close_studio_window])
        .run(tauri::generate_context!())
        .expect("error while running UG.IA Studio");
}
