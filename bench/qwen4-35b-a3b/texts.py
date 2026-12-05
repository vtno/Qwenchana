"""Fixed texts for perplexity and token-level comparisons (generic, no personal content)."""

PASSAGES = {
    "prose": (
        "The history of the bicycle is a story of many inventors working over a long period. "
        "Early designs in the nineteenth century had no pedals at all; riders pushed themselves along "
        "with their feet. Later, cranks and pedals were attached directly to the front wheel, which led "
        "to the high-wheeled machines of the 1870s. These were fast but dangerous, because a rider sat "
        "far above the ground and could be thrown forward by a small obstacle. The safety bicycle, with "
        "two wheels of similar size and a chain driving the rear wheel, solved this problem and quickly "
        "became popular. Pneumatic tires, introduced soon after, made riding far more comfortable. By the "
        "end of the century, cycling clubs had formed in many countries, and the bicycle had changed how "
        "ordinary people traveled, worked, and spent their free time."
    ),
    "code": (
        "def merge_sorted(a, b):\n"
        "    \"\"\"Merge two sorted lists into one sorted list.\"\"\"\n"
        "    result = []\n    i = j = 0\n"
        "    while i < len(a) and j < len(b):\n"
        "        if a[i] <= b[j]:\n            result.append(a[i])\n            i += 1\n"
        "        else:\n            result.append(b[j])\n            j += 1\n"
        "    result.extend(a[i:])\n    result.extend(b[j:])\n    return result\n\n\n"
        "def binary_search(items, target):\n    lo, hi = 0, len(items) - 1\n"
        "    while lo <= hi:\n        mid = (lo + hi) // 2\n"
        "        if items[mid] == target:\n            return mid\n"
        "        if items[mid] < target:\n            lo = mid + 1\n"
        "        else:\n            hi = mid - 1\n    return -1\n"
    ),
    "math": (
        "Problem: A tank is filled by two pipes. The first pipe fills the tank in 6 hours and the second "
        "in 3 hours. How long does it take to fill the tank with both pipes open?\n"
        "Solution: In one hour the first pipe fills 1/6 of the tank and the second fills 1/3 of the tank. "
        "Together they fill 1/6 + 1/3 = 1/6 + 2/6 = 3/6 = 1/2 of the tank per hour. Therefore both pipes "
        "together fill the tank in 2 hours.\n\n"
        "Problem: The sum of three consecutive even integers is 78. What are the integers?\n"
        "Solution: Let the integers be n, n + 2 and n + 4. Then 3n + 6 = 78, so 3n = 72 and n = 24. "
        "The integers are 24, 26 and 28."
    ),
}


EXTRA = {
    "news": (
        "City officials announced on Tuesday that the downtown library will reopen next month after a two-year "
        "renovation. The project added a children's reading room, a small recording studio and solar panels on "
        "the roof. Visitors will be able to borrow laptops for up to three hours, and the building will stay "
        "open until nine in the evening on weekdays. The renovation came in slightly under budget, according to "
        "the city's finance department, which credited lower material costs in the second year of construction."
    ),
    "json": (
        '{"order_id": 48213, "status": "shipped", "items": [{"sku": "BK-1042", "name": "Trail runner", '
        '"size": 10.5, "qty": 1, "price": 129.99}, {"sku": "SK-2210", "name": "Wool socks", "size": "L", '
        '"qty": 3, "price": 14.5}], "shipping": {"carrier": "UPS", "tracking": "1Z999AA10123456784", '
        '"estimated_delivery": "2026-12-08"}, "total": 173.49, "currency": "USD"}'
    ),
    "spanish": (
        "La tienda abre a las diez de la mañana y cierra a las ocho de la noche. Los zapatos nuevos llegan el "
        "viernes, pero algunos modelos se venden solo en la tienda física. Si un cliente quiere reservar un par, "
        "puede llamar por teléfono o escribir un mensaje, y el equipo le confirmará la talla disponible."
    ),
}

TEXTS = {**PASSAGES, **EXTRA}
