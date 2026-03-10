import logging
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

from .config import (
    OBSIDIAN_CLI_BIN,
    OBSIDIAN_SYNC_ITEMS_LIMIT,
    OBSIDIAN_VAULT_PATH,
    OBSIDIAN_XLIKE_ROOT,
    OUTPUT_DIR,
)

logger = logging.getLogger(__name__)


class ObsidianSyncError(RuntimeError):
    """Raised when Obsidian sync fails."""


class ObsidianSyncer:
    def __init__(
        self,
        output_dir: Path = OUTPUT_DIR,
        vault_path: Optional[str] = OBSIDIAN_VAULT_PATH,
        xlike_root: str = OBSIDIAN_XLIKE_ROOT,
        items_limit: int = OBSIDIAN_SYNC_ITEMS_LIMIT,
        cli_bin: str = OBSIDIAN_CLI_BIN,
    ):
        self.output_dir = Path(output_dir)
        self.vault_path = Path(vault_path).expanduser() if vault_path else None
        self.xlike_root = xlike_root.strip().strip("/")
        self.items_limit = max(1, int(items_limit))
        self.cli_bin = cli_bin

    def run(self) -> None:
        self._validate()
        self._check_cli_available()

        items = self._collect_recent_items()
        weekly = self._collect_weekly_reports()

        logger.info(
            "Obsidian sync starting: %d item files, %d weekly files.",
            len(items),
            len(weekly),
        )

        if not items and not weekly:
            logger.info("No markdown reports found under output/ to sync.")
            return

        created_items = 0
        skipped_items = 0
        updated_weekly = 0

        for source in items:
            created = self._sync_markdown(
                source_path=source,
                overwrite=False,
                skip_if_exists=True,
            )
            if created:
                created_items += 1
            else:
                skipped_items += 1

        for source in weekly:
            self._sync_markdown(
                source_path=source,
                overwrite=True,
                skip_if_exists=False,
            )
            updated_weekly += 1

        logger.info(
            "Obsidian sync completed. items_created=%d items_skipped=%d weekly_synced=%d",
            created_items,
            skipped_items,
            updated_weekly,
        )

    def _validate(self) -> None:
        if not self.vault_path:
            raise ObsidianSyncError(
                "Missing OBSIDIAN_VAULT_PATH. Set it to your Obsidian vault root path."
            )
        if not self.vault_path.exists() or not self.vault_path.is_dir():
            raise ObsidianSyncError(
                f"Invalid OBSIDIAN_VAULT_PATH: '{self.vault_path}'. Directory does not exist."
            )
        if not self.xlike_root:
            raise ObsidianSyncError("OBSIDIAN_XLIKE_ROOT cannot be empty.")
        if self.items_limit <= 0:
            raise ObsidianSyncError("OBSIDIAN_SYNC_ITEMS_LIMIT must be > 0.")

    def _check_cli_available(self) -> None:
        try:
            result = subprocess.run(
                [self.cli_bin, "version"],
                cwd=str(self.vault_path),
                capture_output=True,
                text=True,
                check=True,
                timeout=15,
            )
            output = self._combined_output(result)
            self._assert_cli_output_ok(output, context="version check")
            logger.info(
                "Obsidian CLI is available: %s",
                output.strip() or "version command succeeded",
            )
        except FileNotFoundError as exc:
            raise ObsidianSyncError(
                f"Obsidian CLI '{self.cli_bin}' was not found. "
                "Install/enable Obsidian CLI first (Obsidian 1.12+), then retry."
            ) from exc
        except subprocess.CalledProcessError as exc:
            stderr = (exc.stderr or "").strip()
            stdout = (exc.stdout or "").strip()
            detail = stderr or stdout or "unknown error"
            raise ObsidianSyncError(
                f"Obsidian CLI health check failed: {detail}"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            logger.warning(
                "Obsidian CLI version check timed out after %ss. Continuing with sync commands.",
                exc.timeout,
            )

    def _collect_recent_items(self) -> List[Path]:
        items_root = self.output_dir / "items"
        if not items_root.exists():
            return []
        files = [path for path in items_root.rglob("*.md") if path.is_file()]
        files.sort(key=self._item_sort_key, reverse=True)
        return files[: self.items_limit]

    def _collect_weekly_reports(self) -> List[Path]:
        weekly_root = self.output_dir / "weekly"
        if not weekly_root.exists():
            return []
        return sorted([path for path in weekly_root.glob("*.md") if path.is_file()])

    def _item_sort_key(self, path: Path) -> Tuple[datetime, float]:
        filename = path.name
        parsed_date: Optional[datetime] = None
        try:
            parsed_date = datetime.strptime(filename[:10], "%Y-%m-%d")
        except ValueError:
            parsed_date = None
        mtime = path.stat().st_mtime
        return (parsed_date or datetime.min, mtime)

    def _sync_markdown(self, source_path: Path, overwrite: bool, skip_if_exists: bool) -> bool:
        target_rel_path = self._target_relative_path(source_path)
        target_abs_path = self.vault_path / target_rel_path

        if skip_if_exists and target_abs_path.exists():
            logger.info("Skip existing item: %s", target_rel_path.as_posix())
            return False

        content = source_path.read_text(encoding="utf-8")
        escaped_content = self._escape_content_for_cli(content)

        cmd = [
            self.cli_bin,
            "create",
            f"path={target_rel_path.as_posix()}",
            f"content={escaped_content}",
        ]
        if overwrite:
            cmd.append("overwrite")

        try:
            result = subprocess.run(
                cmd,
                cwd=str(self.vault_path),
                capture_output=True,
                text=True,
                check=True,
                timeout=20,
            )
            output = self._combined_output(result)
            self._assert_cli_output_ok(output, context=f"sync {target_rel_path.as_posix()}")
            self._verify_target_content(target_abs_path, content)
            logger.info(
                "%s file via Obsidian CLI: %s",
                "Updated" if overwrite else "Created",
                target_rel_path.as_posix(),
            )
            return True
        except subprocess.CalledProcessError as exc:
            stderr = (exc.stderr or "").strip()
            stdout = (exc.stdout or "").strip()
            detail = stderr or stdout or "unknown error"
            raise ObsidianSyncError(
                f"Failed to sync '{source_path}': {detail}"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise ObsidianSyncError(
                f"Sync command timed out after {exc.timeout}s for '{source_path}'."
            ) from exc

    def _target_relative_path(self, source_path: Path) -> Path:
        source_rel = source_path.relative_to(self.output_dir)
        return Path(self.xlike_root) / source_rel

    def _escape_content_for_cli(self, content: str) -> str:
        # Convert multiline markdown to Obsidian CLI-compatible escaped content argument.
        normalized = content.replace("\r\n", "\n").replace("\r", "\n")
        normalized = normalized.replace("\\", "\\\\")
        normalized = normalized.replace('"', '\\"')
        normalized = normalized.replace("\t", "\\t")
        normalized = normalized.replace("\n", "\\n")
        return normalized

    def _combined_output(self, result: subprocess.CompletedProcess) -> str:
        stdout = (result.stdout or "").strip()
        stderr = (result.stderr or "").strip()
        if stdout and stderr:
            return f"{stdout}\n{stderr}"
        return stdout or stderr

    def _assert_cli_output_ok(self, output: str, context: str) -> None:
        for raw_line in output.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            lower = line.lower()
            if lower.startswith("error:") or lower == "vault not found.":
                raise ObsidianSyncError(
                    f"Obsidian CLI {context} reported error: {output.strip()}"
                )

    def _verify_target_content(self, target_abs_path: Path, expected_content: str) -> None:
        # Old Obsidian installers may report success but not actually write.
        retries = 6
        delay_s = 0.25
        for _ in range(retries):
            if target_abs_path.exists():
                current = target_abs_path.read_text(encoding="utf-8")
                if current == expected_content:
                    return
            time.sleep(delay_s)
        raise ObsidianSyncError(
            f"File verification failed after sync: '{target_abs_path}'. "
            "CLI command returned but target file/content was not updated."
        )
