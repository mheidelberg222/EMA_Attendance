package com.ema.attendance;

import android.app.Activity;
import android.app.Dialog;
import android.hardware.Camera;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Matrix;
import android.media.ExifInterface;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import android.net.Uri;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ImageView;
import android.widget.TextView;
import android.content.Intent;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.io.InputStream;

/** Small, explicit front-camera bridge. No background or hidden capture. */
@SuppressWarnings("deprecation")
public final class NativeBridge {
    private static volatile String state = "idle";
    private static volatile String detail = "";
    public static String getState() { return state; }
    public static String getDetail() { return detail; }
    public static void launch(Activity activity, String path, String logoPath, int fallbackRotation) {
        if (state.equals("pending")) return;
        state = "pending"; detail = "";
        activity.runOnUiThread(() -> {
            try { new Capture(activity, path, logoPath, fallbackRotation).show(); }
            catch (Exception e) { detail = e.toString(); state = "error"; }
        });
    }
    private static final class Capture implements SurfaceHolder.Callback {
        final Activity activity; final String path; final int fallbackRotation;
        final Dialog dialog; final SurfaceView preview; final Button button;
        Camera camera; boolean closed = false;
        Capture(Activity a, String p, String logoPath, int rotation) {
            activity = a; path = p; fallbackRotation = rotation == 180 ? 180 : 0;
            dialog = new Dialog(a); dialog.setTitle("Attendance photograph");
            LinearLayout layout = new LinearLayout(a); layout.setOrientation(LinearLayout.VERTICAL);
            float density = a.getResources().getDisplayMetrics().density;
            LinearLayout header = new LinearLayout(a);
            header.setOrientation(LinearLayout.HORIZONTAL);
            header.setGravity(android.view.Gravity.CENTER_VERTICAL);
            header.setPadding(Math.round(12*density), Math.round(4*density), Math.round(12*density), Math.round(4*density));
            ImageView logo = new ImageView(a);
            logo.setContentDescription("EMA Electromechanics");
            logo.setScaleType(ImageView.ScaleType.FIT_CENTER);
            Bitmap bitmap = BitmapFactory.decodeFile(logoPath);
            if (bitmap != null) logo.setImageBitmap(bitmap);
            header.addView(logo, new LinearLayout.LayoutParams(Math.round(184*density), Math.round(47*density)));
            TextView prompt = new TextView(a); prompt.setText("Face the front camera, then tap Capture & sign in.");
            prompt.setPadding(Math.round(12*density), 0, 0, 0);
            header.addView(prompt, new LinearLayout.LayoutParams(0, -2, 1f));
            layout.addView(header);
            preview = new SurfaceView(a);
            layout.addView(preview, new LinearLayout.LayoutParams(-1, 0, 1f));
            LinearLayout controls = new LinearLayout(a);
            button = new Button(a); button.setText("3. Capture & Sign In");
            button.setAllCaps(false);
            button.setTextColor(android.graphics.Color.WHITE);
            button.setBackgroundTintList(new android.content.res.ColorStateList(
                new int[][] {
                    new int[] {-android.R.attr.state_enabled},
                    new int[] {android.R.attr.state_pressed},
                    new int[] {}
                },
                new int[] {
                    android.graphics.Color.parseColor("#757575"),
                    android.graphics.Color.parseColor("#166534"),
                    android.graphics.Color.parseColor("#15803D")
                }
            ));
            button.setEnabled(false);
            Button cancel = new Button(a); cancel.setText("Cancel");
            controls.addView(button,new LinearLayout.LayoutParams(0,-2,1f));
            controls.addView(cancel,new LinearLayout.LayoutParams(0,-2,1f));
            layout.addView(controls); dialog.setContentView(layout);
            dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
            preview.getHolder().addCallback(this);
            button.setOnClickListener(v -> capture());
            cancel.setOnClickListener(v -> dialog.dismiss());
            dialog.setOnDismissListener(d -> {
                closed = true; release();
                if (state.equals("pending")) state = "cancelled";
            });
        }
        void show() { dialog.show(); dialog.getWindow().setLayout(-1,-1); }
        void fail(Exception e) { detail = e.toString(); state = "error"; dialog.dismiss(); }
        @Override public void surfaceCreated(SurfaceHolder holder) {
            if (closed) return;
            try {
                int id = -1; Camera.CameraInfo info = new Camera.CameraInfo();
                for (int i=0;i<Camera.getNumberOfCameras();i++) {
                    Camera.getCameraInfo(i,info);
                    if (info.facing==Camera.CameraInfo.CAMERA_FACING_FRONT) { id=i; break; }
                }
                if (id<0) throw new IllegalStateException("No front-facing camera found");
                camera = Camera.open(id);
                int r=activity.getWindowManager().getDefaultDisplay().getRotation();
                int degrees = r==Surface.ROTATION_90?90:r==Surface.ROTATION_180?180:r==Surface.ROTATION_270?270:0;
                camera.setDisplayOrientation((360-(info.orientation+degrees)%360)%360);
                Camera.Parameters params=camera.getParameters();
                params.setRotation((info.orientation-degrees+360)%360);
                params.setJpegQuality(85); camera.setParameters(params);
                camera.setPreviewDisplay(holder); camera.startPreview(); button.setEnabled(true);
            } catch(Exception e) { fail(e); }
        }
        @Override public void surfaceChanged(SurfaceHolder holder,int format,int width,int height) { }
        @Override public void surfaceDestroyed(SurfaceHolder holder) {
            release(); if (!closed && state.equals("pending")) dialog.dismiss();
        }
        void capture() {
            if (camera==null || closed) return;
            button.setEnabled(false);
            try {
                camera.takePicture(null,null,(data,c) -> {
                    if (closed) return;
                    try (FileOutputStream out = new FileOutputStream(path)) {
                        writeUprightJpeg(data, out, fallbackRotation); out.flush(); out.getFD().sync();
                    } catch(Exception e) { fail(e); return; }
                    state="success"; dialog.dismiss();
                });
            } catch(Exception e) { fail(e); }
        }
        void release() {
            if(camera!=null) {
                try { camera.stopPreview(); } catch(Exception ignored) { }
                try { camera.release(); } catch(Exception ignored) { }
                camera=null;
            }
        }
    }
    /** Normalize pixel orientation rather than relying on the image viewer to read EXIF. */
    private static void writeUprightJpeg(byte[] data, OutputStream out, int fallbackRotation) throws IOException {
        ExifInterface exif = new ExifInterface(new ByteArrayInputStream(data));
        int orientation = exif.getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_UNDEFINED);
        Matrix transform = new Matrix();
        switch (orientation) {
            case ExifInterface.ORIENTATION_FLIP_HORIZONTAL: transform.setScale(-1, 1); break;
            case ExifInterface.ORIENTATION_ROTATE_180: transform.setRotate(180); break;
            case ExifInterface.ORIENTATION_FLIP_VERTICAL: transform.setScale(1, -1); break;
            case ExifInterface.ORIENTATION_TRANSPOSE: transform.setRotate(90); transform.postScale(-1, 1); break;
            case ExifInterface.ORIENTATION_ROTATE_90: transform.setRotate(90); break;
            case ExifInterface.ORIENTATION_TRANSVERSE: transform.setRotate(-90); transform.postScale(-1, 1); break;
            case ExifInterface.ORIENTATION_ROTATE_270: transform.setRotate(-90); break;
            default: transform.setRotate(fallbackRotation); break;
        }
        Bitmap original = BitmapFactory.decodeByteArray(data, 0, data.length);
        if (original == null) throw new IOException("Unable to decode camera photograph");
        Bitmap corrected = original;
        try {
            if (!transform.isIdentity()) {
                corrected = Bitmap.createBitmap(original, 0, 0, original.getWidth(), original.getHeight(), transform, true);
            }
            // Re-encode pixels; no stale EXIF orientation is carried into the stored JPEG.
            if (!corrected.compress(Bitmap.CompressFormat.JPEG, 90, out)) {
                throw new IOException("Unable to encode attendance photograph");
            }
        } finally {
            if (corrected != original) corrected.recycle();
            original.recycle();
        }
    }
    // Printable reports use the Android framework, not ReportLab or new APK dependencies.
    // Input is a rectangular TSV snapshot with control characters removed by Python.
    private static android.text.StaticLayout reportLayout(String text, android.text.TextPaint paint, int width) {
        return android.text.StaticLayout.Builder.obtain(text, 0, text.length(), paint, Math.max(1, width))
            .setIncludePad(false).build();
    }
    private static void drawReportLayout(android.graphics.Canvas canvas, android.text.StaticLayout layout, float x, float y) {
        canvas.save(); canvas.translate(x,y); layout.draw(canvas); canvas.restore();
    }
    public static void createReportPdf(String path, String title, String note, String tsv) throws IOException {
        String[] lines = tsv.split("\\n", -1);
        String[] headers = lines[0].split("\\t", -1);
        int cols = headers.length;
        if (cols < 3) throw new IOException("Invalid report columns");
        // Landscape A3 for broad calendar/year tables, landscape A4 for daily.
        int width = cols > 10 ? 1191 : 842, height = cols > 10 ? 842 : 595;
        int margin = 24, contentWidth = width - 2*margin;
        int[] widths = new int[cols]; widths[0] = 90; widths[1] = 155;
        int remaining = contentWidth - widths[0] - widths[1];
        for (int c=2;c<cols;c++) widths[c] = remaining/(cols-2);
        widths[cols-1] += remaining%(cols-2);
        android.text.TextPaint body = new android.text.TextPaint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        body.setTextSize(cols>20 ? 8f : 10f); body.setColor(android.graphics.Color.BLACK);
        android.text.TextPaint heading = new android.text.TextPaint(body); heading.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        android.text.TextPaint notePaint = new android.text.TextPaint(body); notePaint.setTextSize(10f);
        android.text.StaticLayout notes = reportLayout(note,notePaint,contentWidth);
        android.graphics.Paint paint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        android.graphics.pdf.PdfDocument doc = new android.graphics.pdf.PdfDocument();
        android.graphics.pdf.PdfDocument.Page page = null;
        int pageNumber=0, y=0, index=1;
        try {
            do {
                page = doc.startPage(new android.graphics.pdf.PdfDocument.PageInfo.Builder(width,height,++pageNumber).create());
                android.graphics.Canvas canvas=page.getCanvas();
                paint.setColor(android.graphics.Color.rgb(33,39,49)); paint.setTextSize(18f); paint.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
                canvas.drawText(title,margin,margin+17,paint);
                drawReportLayout(canvas,notes,margin,margin+25);
                y=margin+25+notes.getHeight()+10;
                y+=drawReportRow(canvas,headers,widths,heading,paint,margin,y,true);
                while (index<lines.length) {
                    String[] cells=lines[index].split("\\t",-1);
                    if (cells.length!=cols) throw new IOException("Invalid report row");
                    int rowHeight=reportRowHeight(cells,widths,body);
                    if (y+rowHeight>height-margin-20) {
                        // Names/IDs are bounded in the existing roster; fail rather than omit a row.
                        if (y==margin+25+notes.getHeight()+10+reportRowHeight(headers,widths,heading))
                            throw new IOException("A report row is too tall for a page");
                        break;
                    }
                    y+=drawReportRow(canvas,cells,widths,body,paint,margin,y,false); index++;
                }
                if(lines.length==1) {paint.setTextSize(11f); paint.setColor(android.graphics.Color.BLACK); canvas.drawText("No employee records for this selection.",margin,y+18,paint);}
                paint.setTextSize(10f); paint.setColor(android.graphics.Color.DKGRAY); canvas.drawText("Page "+pageNumber,margin,height-margin,paint);
                doc.finishPage(page); page=null;
            } while(index<lines.length);
            try (FileOutputStream out=new FileOutputStream(path)) { doc.writeTo(out); }
        } finally {
            if(page!=null) doc.finishPage(page);
            doc.close();
        }
    }
    private static int reportRowHeight(String[] cells, int[] widths, android.text.TextPaint text) {
        int h=21;
        for(int c=0;c<cells.length;c++) h=Math.max(h,reportLayout(cells[c],text,widths[c]-8).getHeight()+8);
        return h;
    }
    private static int drawReportRow(android.graphics.Canvas canvas,String[] cells,int[] widths,android.text.TextPaint text,android.graphics.Paint paint,int x,int y,boolean header) {
        int h=reportRowHeight(cells,widths,text);
        for(int c=0;c<cells.length;c++) {
            paint.setStyle(android.graphics.Paint.Style.FILL);
            paint.setColor(header ? android.graphics.Color.rgb(222,229,238) : cells[c].equals("P") ? android.graphics.Color.rgb(222,242,225) : android.graphics.Color.WHITE);
            canvas.drawRect(x,y,x+widths[c],y+h,paint);
            paint.setStyle(android.graphics.Paint.Style.STROKE); paint.setStrokeWidth(.5f); paint.setColor(android.graphics.Color.LTGRAY);
            canvas.drawRect(x,y,x+widths[c],y+h,paint); paint.setStyle(android.graphics.Paint.Style.FILL);
            drawReportLayout(canvas,reportLayout(cells[c],text,widths[c]-8),x+4,y+4); x+=widths[c];
        }
        return h;
    }
    private static volatile String exportError = "";
    public static String getExportError() { return exportError; }
    public static void openExport(Activity a, String filename, int request) {
        exportError = "";
        a.runOnUiThread(() -> {
            Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE); i.setType(filename.endsWith(".pdf") ? "application/pdf" : "text/csv");
            i.putExtra(Intent.EXTRA_TITLE,filename);
            try { a.startActivityForResult(i,request); }
            catch (Exception e) { exportError = e.toString(); }
        });
    }
    public static void openImport(Activity a, int request) {
        exportError = "";
        a.runOnUiThread(() -> {
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            // Some Fire OS providers label CSV as text/plain or octet-stream.
            i.setType("*/*");
            try { a.startActivityForResult(i,request); }
            catch (Exception e) { exportError = e.toString(); }
        });
    }
    public static void copyImport(Activity a, Uri uri, String path) throws Exception {
        File target = new File(path);
        try (InputStream in = a.getContentResolver().openInputStream(uri);
             FileOutputStream out = new FileOutputStream(target)) {
            if (in == null) throw new IOException("Could not open selected file");
            byte[] buffer = new byte[8192]; int count; long total = 0;
            while ((count = in.read(buffer)) != -1) {
                total += count;
                if (total > 1048576) throw new IOException("CSV exceeds the 1 MiB limit");
                out.write(buffer, 0, count);
            }
        } catch (Exception e) { target.delete(); throw e; }
    }
    public static void copyExport(Activity a, String path, Uri uri) throws Exception {
        try (FileInputStream in = new FileInputStream(new File(path));
             OutputStream out = a.getContentResolver().openOutputStream(uri,"wt")) {
            if(out==null) throw new IllegalStateException("Could not open destination");
            byte[] buffer=new byte[8192]; int count;
            while((count=in.read(buffer))!=-1) out.write(buffer,0,count);
        }
    }
}
