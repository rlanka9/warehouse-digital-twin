BUILD_VERSION = "v51.2B.8.9.62.2.1"
BUILD_NUMBER = "51.2B.8.9.62.2.1"
PRODUCT_NAME = "Warehouse Digital Twin"


def build_info() -> dict[str, str]:
    return {
        "product": PRODUCT_NAME,
        "build_version": BUILD_VERSION,
        "build_number": BUILD_NUMBER,
    }
