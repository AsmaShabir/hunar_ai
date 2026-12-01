import datetime
import uuid
import logging
from typing import Dict, Any, List, Optional
from app.firebase import get_firestore_client

logger = logging.getLogger("hunar_firestore")

def utcnow_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

class FirestoreDB:
    """
    Authoritative Firestore database layer for Hunar AI backend.
    All data is partitioned by business_id in `businesses/{business_id}/...`.
    Falls back gracefully to an in-memory store if Firestore is not authenticated locally.
    """
    _local_store: Dict[str, Dict[str, Dict[str, Any]]] = {}
    _mock_mode: bool = False

    @classmethod
    def _get_collection(cls, business_id: str, collection_name: str):
        import os
        if cls._mock_mode or os.environ.get("HUNAR_TEST_MOCK_FIRESTORE") == "1":
            return None
        client = get_firestore_client()
        if client:
            try:
                return client.collection("businesses").document(business_id).collection(collection_name)
            except Exception as e:
                logger.warning(f"Firestore collection access error: {e}")
        return None

    @classmethod
    def _get_document(cls, business_id: str, collection_name: str, doc_id: str):
        coll = cls._get_collection(business_id, collection_name)
        if coll is not None:
            try:
                return coll.document(str(doc_id))
            except Exception as e:
                logger.warning(f"Firestore document access error: {e}")
        return None

    # --- Profile ---
    @classmethod
    def get_business_profile(cls, business_id: str = "default_business") -> Dict[str, Any]:
        doc_ref = cls._get_document(business_id, "profile", "data")
        if doc_ref is not None:
            try:
                doc = doc_ref.get()
                if doc.exists:
                    data = doc.to_dict()
                    data["id"] = 1
                    return data
            except Exception as e:
                logger.warning(f"Firestore get_business_profile error: {e}")

        # Local fallback check
        cls._local_store.setdefault(business_id, {}).setdefault("profile", {})
        if "data" in cls._local_store[business_id]["profile"]:
            return cls._local_store[business_id]["profile"]["data"]

        # Default fresh profile
        default_profile = {
            "id": 1,
            "owner_name": "Business Owner",
            "business_name": "My Business",
            "business_type": "Home Business",
            "city": "Lahore",
            "currency": "PKR",
            "language": "en",
            "working_hours": "09:00 - 18:00",
            "working_days": "Mon,Tue,Wed,Thu,Fri,Sat,Sun",
            "daily_capacity": 5,
            "default_margin": 40.0,
            "created_at": utcnow_iso(),
            "updated_at": utcnow_iso(),
        }
        cls.save_business_profile(business_id, default_profile)
        return default_profile

    @classmethod
    def save_business_profile(cls, business_id: str, profile_data: Dict[str, Any]) -> Dict[str, Any]:
        profile_data["updated_at"] = utcnow_iso()
        if "created_at" not in profile_data:
            profile_data["created_at"] = utcnow_iso()
        if "id" not in profile_data:
            profile_data["id"] = 1

        doc_ref = cls._get_document(business_id, "profile", "data")
        if doc_ref is not None:
            try:
                doc_ref.set(profile_data, merge=True)
            except Exception as e:
                logger.warning(f"Firestore save_business_profile error: {e}")

        cls._local_store.setdefault(business_id, {}).setdefault("profile", {})
        cls._local_store[business_id]["profile"]["data"] = profile_data
        return profile_data

    # --- Generic Collection Operations ---
    @classmethod
    def list_documents(cls, business_id: str, collection_name: str) -> List[Dict[str, Any]]:
        coll = cls._get_collection(business_id, collection_name)
        if coll is not None:
            try:
                docs = coll.stream()
                results = []
                for d in docs:
                    item = d.to_dict()
                    if "id" not in item:
                        item["id"] = d.id
                    results.append(item)
                return results
            except Exception as e:
                logger.warning(f"Firestore list_documents error ({collection_name}): {e}")

        # Local fallback
        coll_dict = cls._local_store.setdefault(business_id, {}).setdefault(collection_name, {})
        return list(coll_dict.values())

    @classmethod
    def get_document(cls, business_id: str, collection_name: str, doc_id: Any) -> Optional[Dict[str, Any]]:
        str_id = str(doc_id)
        doc_ref = cls._get_document(business_id, collection_name, str_id)
        if doc_ref is not None:
            try:
                doc = doc_ref.get()
                if doc.exists:
                    item = doc.to_dict()
                    if "id" not in item:
                        item["id"] = doc.id
                    return item
            except Exception as e:
                logger.warning(f"Firestore get_document error ({collection_name}/{str_id}): {e}")

        coll_dict = cls._local_store.setdefault(business_id, {}).setdefault(collection_name, {})
        return coll_dict.get(str_id)

    @classmethod
    def save_document(cls, business_id: str, collection_name: str, doc_id: Any, data: Dict[str, Any]) -> Dict[str, Any]:
        str_id = str(doc_id)
        data["id"] = doc_id
        if "updated_at" not in data:
            data["updated_at"] = utcnow_iso()
        if "created_at" not in data:
            data["created_at"] = utcnow_iso()

        doc_ref = cls._get_document(business_id, collection_name, str_id)
        if doc_ref is not None:
            try:
                doc_ref.set(data, merge=True)
            except Exception as e:
                logger.warning(f"Firestore save_document error ({collection_name}/{str_id}): {e}")

        cls._local_store.setdefault(business_id, {}).setdefault(collection_name, {})[str_id] = data
        return data

    @classmethod
    def delete_document(cls, business_id: str, collection_name: str, doc_id: Any) -> bool:
        str_id = str(doc_id)
        doc_ref = cls._get_document(business_id, collection_name, str_id)
        if doc_ref is not None:
            try:
                doc_ref.delete()
            except Exception as e:
                logger.warning(f"Firestore delete_document error ({collection_name}/{str_id}): {e}")

        cls._local_store.setdefault(business_id, {}).setdefault(collection_name, {}).pop(str_id, None)
        return True

    @classmethod
    def clear_business_data(cls, business_id: str):
        """Clears all orders, customers, inventory, finance for a clean workspace."""
        collections_to_clear = [
            "orders", "customers", "products", "inventory", "payments",
            "expenses", "shopping_lists", "tasks", "notifications",
            "agent_sessions", "agent_actions", "agent_logs", "sync_operations"
        ]
        for coll_name in collections_to_clear:
            coll = cls._get_collection(business_id, coll_name)
            if coll is not None:
                try:
                    for d in coll.stream():
                        d.reference.delete()
                except Exception as e:
                    logger.warning(f"Firestore clear collection error ({coll_name}): {e}")
            cls._local_store.setdefault(business_id, {})[coll_name] = {}

        # Reset profile to clean state
        cls.save_business_profile(business_id, {
            "id": 1,
            "owner_name": "Business Owner",
            "business_name": "My Business",
            "business_type": "Home Business",
            "city": "Lahore",
            "currency": "PKR",
            "language": "en",
            "working_hours": "09:00 - 18:00",
            "working_days": "Mon,Tue,Wed,Thu,Fri,Sat,Sun",
            "daily_capacity": 5,
            "default_margin": 40.0,
            "created_at": utcnow_iso(),
            "updated_at": utcnow_iso(),
        })
