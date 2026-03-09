from abc import ABC, abstractmethod
from ..llm.client import llm_client
from ..config import LM_STUDIO_MODEL_NAME

class BaseAgent(ABC):
    def __init__(self, model=LM_STUDIO_MODEL_NAME):
        self.llm = llm_client
        self.model = model

    @abstractmethod
    def run(self, input_data):
        pass
