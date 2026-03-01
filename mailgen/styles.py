from enum import Enum

class Audience(str, Enum):
    JUNIOR = "junior"
    PEER = "peer"
    LEAD = "lead"
    MANAGEMENT = "management"
    CROSS_TEAM = "cross_team"
    EXTERNAL_FORMAL = "external_formal"
