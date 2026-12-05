"""Which NVIDIA Jetson module a 699-pin carrier connector holds.

The Jetson AGX Orin and the Jetson Thor modules sit on the same connector
(Molex 203456-0003), so the part number in a netlist cannot tell them apart.
The pin function names of the symbol can: each module has interfaces the
other has on none of its pins.

A module model claims the connector when the symbol carries at least one pin
name of its own module and none of the other's (:func:`module_of`).  A
symbol with neither, or with both, is claimed by no model and is listed by
the checks as a part without one.  The answer does not depend on the order
in which the models are registered.
"""

from __future__ import annotations

from ..netlist import Part

AGX_ORIN = "Jetson AGX Orin"
THOR = "Jetson Thor"

# Pin names of one module that are on no pin of the other, a name with alternates (FSI_GPIO08/CAN0_DIN) taken as
# each of them.  Whole interfaces only: names that differ in a count (GPIO44, UPHY_RX17) or that the other
# module's documents use for something else (HPD1, DP_AUX_CH1_P) are left out.
#
# AGX Orin: the names are in the pin table of this package, which has all 699 pins; none of them is on a pin of
# NVIDIA's Jetson Thor Pin Descriptions v1.0.  Thor: the names are in this package's Thor pin table, and none is
# in NVIDIA's Jetson AGX Orin pin description workbook, design guide or data sheet (DG-10653-001 v1.7,
# DS-10662-001 v1.8).
ONLY: dict[str, frozenset[str]] = {
    AGX_ORIN: frozenset(
        [f"HDMI_DP2_TX{n}_{s}" for n in range(4) for s in "PN"]
        + [f"DP{n}_AUX_CH_{s}" for n in range(3) for s in "PN"]
        + [f"RGMII_{way}D{n}" for way in "RT" for n in range(4)]
        + ["RGMII_RXC", "RGMII_RX_CTL", "RGMII_TXC", "RGMII_TX_CTL"]
        + ["RGMII_SMA_MDC", "RGMII_SMA_MDIO", "ENET_INT", "ENET_RST_N"]
        + ["SDCARD_CLK", "SDCARD_CMD"]
        + [f"SDCARD_D{n}" for n in range(4)]
        + ["WDT_RESET_OUT_N"]
    ),
    THOR: frozenset(
        [f"FSI_GPIO{n:02d}" for n in (7, 8, 9, 10)]
        + [
            f"DP1_D{n}_HDMI_{lane}_{s}"
            for n, lane in enumerate(("D2", "D1", "D0", "CK"))
            for s in "PN"
        ]
        + [f"CAN{n}_{way}" for n in (2, 3) for way in ("DIN", "DOUT")]
        + [f"UPHY_REFCLK{n}_{s}" for n in (5, 6) for s in "PN"]
        + ["I2C0_CLK", "I2C0_DAT"]
    ),
}


def pin_names(part: Part) -> set[str]:
    """Pin function names of a symbol; a name with alternates counts as each of them."""
    return {alt for pin in part.pins.values() for alt in pin.clean_name.split("/")}


def module_of(part: Part) -> str | None:
    """The module whose pin names the symbol carries, or None when the names do not say."""
    names = pin_names(part)
    found = [module for module, only in ONLY.items() if names & only]
    return found[0] if len(found) == 1 else None


__all__ = ["AGX_ORIN", "ONLY", "THOR", "module_of", "pin_names"]
