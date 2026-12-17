/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "edid.h"

#include <algorithm>
#include <array>
#include <numeric>

namespace OledCare
{

namespace
{

constexpr size_t s_blockSize = 128;
using Block = std::span<const quint8, s_blockSize>;

bool sumsToZero(std::span<const quint8> data)
{
    return std::accumulate(data.begin(),
                           data.end(),
                           quint8(0),
                           [](quint8 sum, quint8 byte) {
                               return quint8(sum + byte);
                           })
        == 0;
}

// Up to 13 characters, ended by a line feed and padded with spaces. They go to logs and to D-Bus: printable ASCII only.
QString text(std::span<const quint8> data)
{
    QString result;
    for (const quint8 byte : data) {
        if (byte == '\n') {
            break;
        }
        result += byte >= 0x20 && byte < 0x7f ? QLatin1Char(char(byte)) : QLatin1Char('?');
    }
    return result.trimmed();
}

// VESA DisplayID 2.0: the technology is in bits 4 to 6 of byte 27 of the Display Parameters data block.
PanelType technology(Block extension)
{
    constexpr quint8 displayIdExtension = 0x70;
    constexpr quint8 displayParameters = 0x21;
    constexpr size_t technologyOffset = 27;
    if (extension[0] != displayIdExtension || extension[1] >> 4 != 2) {
        return PanelType::Unknown;
    }
    // The section is the version, the length, two more bytes, the data blocks and a checksum. The last byte is of the EDID.
    const size_t length = extension[2];
    const auto section = extension.subspan(1, s_blockSize - 2);
    if (4 + length + 1 > section.size() || !sumsToZero(section.first(4 + length + 1))) {
        return PanelType::Unknown;
    }
    auto blocks = section.subspan(4, length);
    while (blocks.size() >= 3) {
        const quint8 tag = blocks[0];
        const size_t size = blocks[2];
        if ((tag == 0 && size == 0) || blocks.size() < 3 + size) {
            break;
        }
        if (tag == displayParameters && size > technologyOffset) {
            switch (blocks[3 + technologyOffset] >> 4 & 7) {
            case 1:
                return PanelType::Lcd;
            case 2:
                return PanelType::Oled;
            default:
                return PanelType::Unknown;
            }
        }
        blocks = blocks.subspan(3 + size);
    }
    return PanelType::Unknown;
}

}

std::optional<Edid> Edid::parse(std::span<const quint8> data)
{
    constexpr std::array<quint8, 8> header = {0x00, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x00};
    if (data.size() < s_blockSize || !std::ranges::equal(data.first<header.size()>(), header) || !sumsToZero(data.first<s_blockSize>())) {
        return std::nullopt;
    }
    const Block base = data.first<s_blockSize>();

    Edid edid;
    const quint16 manufacturer = quint16(base[8] << 8 | base[9]);
    for (const int shift : {10, 5, 0}) {
        const int letter = manufacturer >> shift & 0x1f;
        edid.manufacturer += letter >= 1 && letter <= 26 ? QLatin1Char(char('A' + letter - 1)) : QLatin1Char('?');
    }
    for (const size_t offset : {54, 72, 90, 108}) {
        const auto descriptor = base.subspan(offset, 18);
        if (descriptor[0] != 0 || descriptor[1] != 0 || descriptor[2] != 0) {
            continue; // A video mode.
        }
        if (descriptor[3] == 0xfc) {
            edid.name = text(descriptor.subspan(5));
        } else if (descriptor[3] == 0xfe) {
            edid.texts += text(descriptor.subspan(5));
        }
    }
    for (size_t offset = s_blockSize; offset + s_blockSize <= data.size() && edid.declared == PanelType::Unknown; offset += s_blockSize) {
        const Block extension = data.subspan(offset).first<s_blockSize>();
        if (sumsToZero(extension)) {
            edid.declared = technology(extension);
        }
    }
    return edid;
}

}
