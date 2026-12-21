window.ProposalHeatmap = {
  capture(map, heatmapLayer, point, info, square = false) {
    const container = map.getContainer();
    const rect = container.getBoundingClientRect();
    const {x, y} = map.latLngToContainerPoint([point.lat, point.lon]);
    const side = Math.floor(Math.min(rect.width, rect.height, 760));
    if (square && (x < 8 || y < 8 || x > rect.width-8 || y > rect.height-8 ||
        !container.querySelector(".leaflet-tile-loaded"))) {
      throw new Error("เลื่อนหมุดให้อยู่กลางแผนที่และรอแผนที่โหลดเสร็จ");
    }
    const width = square ? side : Math.min(rect.width, 1000);
    const height = square ? side : Math.min(rect.height, 700);
    const left = Math.max(0, Math.min(rect.width - width, x - width / 2));
    const top = Math.max(0, Math.min(rect.height - height, y - height / 2));
    const canvas = document.createElement("canvas");
    canvas.width = Math.floor(width);
    canvas.height = Math.floor(height);
    const ctx = canvas.getContext("2d");
    ctx.translate(-left, -top);
    ctx.fillStyle = getComputedStyle(container).backgroundColor;
    ctx.fillRect(left, top, width, height);

    for (const tile of container.querySelectorAll(".leaflet-tile-loaded")) {
      const box = tile.getBoundingClientRect();
      const tx = box.left - rect.left;
      const ty = box.top - rect.top;
      if (tile.naturalWidth && tx < left + width && tx + box.width > left &&
          ty < top + height && ty + box.height > top) {
        ctx.drawImage(tile, tx, ty, box.width, box.height);
      }
    }
    // Use the rectangles already styled by Planning, including its visible
    // intensity threshold, layer normalization and fragmented cell boundaries.
    heatmapLayer.eachLayer(layer => {
      const bounds = layer.getBounds();
      const nw = map.latLngToContainerPoint(bounds.getNorthWest());
      const se = map.latLngToContainerPoint(bounds.getSouthEast());
      ctx.fillStyle = layer.options.fillColor;
      ctx.globalAlpha = layer.options.fillOpacity;
      if (layer instanceof L.Rectangle) {
        ctx.fillRect(nw.x, nw.y, se.x - nw.x, se.y - nw.y);
      } else {
        ctx.beginPath();
        for (const polygon of layer.getLatLngs()) {
          for (const ring of polygon) {
            ring.forEach((ll, i) => {
              const p = map.latLngToContainerPoint(ll);
              if (i) ctx.lineTo(p.x, p.y);
              else ctx.moveTo(p.x, p.y);
            });
            ctx.closePath();
          }
        }
        ctx.fill("evenodd");
      }
    });
    ctx.globalAlpha = 1;
    ctx.beginPath();
    if (square) {
      ctx.moveTo(x,y);
      ctx.arc(x,y-23,14,Math.PI*.8,Math.PI*2.2);
      ctx.closePath();
    } else ctx.arc(x, y, 7, 0, 2 * Math.PI);
    ctx.fillStyle = "#167cc1";
    ctx.fill();
    ctx.strokeStyle = "white";
    ctx.lineWidth = 2;
    ctx.stroke();
    if (square) {
      ctx.beginPath();
      ctx.arc(x,y-23,5,0,2*Math.PI);
      ctx.fillStyle = "white";
      ctx.fill();
    }
    ctx.font = "12px sans-serif";
    const credit = "© OpenStreetMap contributors";
    const creditWidth = ctx.measureText(credit).width + 12;
    ctx.fillStyle = "white";
    ctx.fillRect(left + width - creditWidth, top + height - 18, creditWidth, 18);
    ctx.fillStyle = "#172a3d";
    ctx.fillText(credit, left + width - creditWidth + 6, top + height - 5);
    return {...info, png_base64: (square ? canvas.toDataURL("image/jpeg", .93) : canvas.toDataURL("image/png")).split(",", 2)[1]};
  },
};
