"""Local-only setup for optional native Spotify and OBS WebSocket controls."""
import argparse
import getpass
import sys
from integration_store import ProtectedStore
from spotify_player import connect, REDIRECT, SpotifyError
from obs_control import OBSControl, OBSError


def spotify():
    print("\nSpotify native volume requires a Premium account and a Spotify Web API developer app.")
    print("Create/select your app at https://developer.spotify.com/dashboard")
    print("Add this exact Redirect URI in the app settings: " + REDIRECT)
    print("Select the Web API option. Do not enter your client secret; this uses PKCE.")
    client = input("Client ID (blank to cancel): ").strip()
    if not client:
        return
    print("Opening Spotify authorization in your default browser. Approve only if you agree.")
    connect(client)
    print("Spotify connected. When Spotify is your selected player, BOER Buddy controls its active playback device.")


def obs():
    print("\nOpen OBS Studio > Tools > WebSocket Server Settings.")
    print("Enable WebSocket server AND password authentication. Do not disable authentication.")
    print("BOER Buddy connects only to this PC's 127.0.0.1 address.")
    port = input("OBS WebSocket port [4455]: ").strip()
    port = int(port) if port else 4455
    if not 1 <= port <= 65535:
        raise ValueError("Invalid port")
    password = getpass.getpass("OBS server password (blank to cancel): ")
    if not password:
        return
    if len(password) > 1024:
        raise ValueError("Password is too long")
    config = {"port": port, "password": password}
    # Validate with a read-only GetVersion request. Never start streaming during setup.
    class Unsaved:
        def load(self):
            return config
    print(OBSControl(Unsaved()).request("obs_test"))
    ProtectedStore("obs").save(config)
    print("OBS connection saved. Assign explicit stream and record actions in your Deck.")


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--spotify", action="store_true")
    group.add_argument("--obs", action="store_true")
    args = parser.parse_args()
    if sys.platform != "win32":
        print("BOER Integrations setup requires Windows.")
        return
    while True:
        try:
            if args.spotify:
                spotify(); break
            if args.obs:
                obs(); break
            print("\nBOER Buddy Integrations\n  1. Connect Spotify\n  2. Connect OBS Studio\n  3. Forget Spotify authorization\n  4. Forget OBS settings\n  5. Exit")
            choice = input("> ").strip()
            if choice == "1":
                spotify()
            elif choice == "2":
                obs()
            elif choice == "3":
                if input("Forget local Spotify tokens? (y/N): ").lower() == "y":
                    ProtectedStore("spotify").clear()
                    print("Local tokens deleted. To revoke the app, visit https://www.spotify.com/account/apps/")
            elif choice == "4":
                if input("Forget local OBS password? (y/N): ").lower() == "y":
                    ProtectedStore("obs").clear()
                    print("OBS settings deleted.")
            elif choice == "5":
                return
        except (SpotifyError, OBSError, ValueError) as exc:
            print(str(exc))
            if args.spotify or args.obs:
                break
        except (OSError, RuntimeError):
            print("Setup unavailable. Check Windows permissions, the local callback port, and network access.")
            if args.spotify or args.obs:
                break
        except (EOFError, KeyboardInterrupt):
            return
    try:
        input("Press Enter to close.")
    except (EOFError, KeyboardInterrupt):
        pass


if __name__ == "__main__":
    main()
