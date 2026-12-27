// Power Query M script mirroring src/cleaning.py for HDHI Admission data.csv
// Replace FilePath with your local path to data/raw/HDHI Admission data.csv before loading.

let
    FilePath = "data/raw/HDHI Admission data.csv",
    Source = Csv.Document(
        File.Contents(FilePath),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    TrimmedColumnNames = Table.TransformColumnNames(PromotedHeaders, each Text.Trim(_)),

    // Standardize literal "EMPTY" and stray "\" values to null (unknown)
    LabCols = {"HB", "TLC", "PLATELETS", "GLUCOSE", "UREA", "CREATININE", "BNP", "EF"},
    ReplaceEmptyLabs = Table.ReplaceValue(
        TrimmedColumnNames, "EMPTY", null, Replacer.ReplaceValue, LabCols
    ),
    ReplaceInvalidChest = Table.ReplaceValue(
        ReplaceEmptyLabs, "\", null, Replacer.ReplaceValue, {"CHEST INFECTION"}
    ),

    // Remove exact duplicate rows
    DeduplicatedRows = Table.Distinct(ReplaceInvalidChest),

    // Standardize text categories
    CleanText = Table.TransformColumns(
        DeduplicatedRows,
        {
            {"GENDER", each Text.Upper(Text.Trim(_)), type text},
            {"RURAL", each Text.Upper(Text.Trim(_)), type text},
            {"TYPE OF ADMISSION-EMERGENCY/OPD", each Text.Upper(Text.Trim(_)), type text},
            {"OUTCOME", each Text.Upper(Text.Trim(_)), type text},
            {"month year", each Text.Trim(_), type text}
        }
    ),

    // Convert numeric types
    TypedNumbers = Table.TransformColumnTypes(
        CleanText,
        {
            {"AGE", Int64.Type},
            {"DURATION OF STAY", Int64.Type},
            {"duration of intensive unit stay", Int64.Type},
            {"HB", type number},
            {"TLC", type number},
            {"PLATELETS", type number},
            {"GLUCOSE", type number},
            {"UREA", type number},
            {"CREATININE", type number},
            {"BNP", type number},
            {"EF", type number}
        },
        "en-US"
    ),

    // Parse D.O.A safely using both en-US (M/D/Y) and en-GB (D/M/Y) fallback
    AddAdmissionDate = Table.AddColumn(
        TypedNumbers,
        "admission_date",
        each
            let
                raw = Text.Trim([D.O.A]),
                my = try Date.FromText("01 " & [month year], "en-GB") otherwise null,
                mdy = try Date.FromText(raw, "en-US") otherwise null,
                dmy = try Date.FromText(raw, "en-GB") otherwise null
            in
                if my <> null and mdy <> null and Date.Year(mdy) = Date.Year(my) and Date.Month(mdy) = Date.Month(my) then mdy
                else if my <> null and dmy <> null and Date.Year(dmy) = Date.Year(my) and Date.Month(dmy) = Date.Month(my) then dmy
                else if mdy <> null then mdy else dmy,
        type date
    ),

    // Derived columns
    AddAdmissionTypeLabel = Table.AddColumn(
        AddAdmissionDate,
        "admission_type_label",
        each if [#"TYPE OF ADMISSION-EMERGENCY/OPD"] = "E" then "Emergency" else if [#"TYPE OF ADMISSION-EMERGENCY/OPD"] = "O" then "OPD" else "Unknown",
        type text
    ),
    AddResidenceLabel = Table.AddColumn(
        AddAdmissionTypeLabel,
        "residence_label",
        each if [RURAL] = "U" then "Urban" else if [RURAL] = "R" then "Rural" else "Unknown",
        type text
    ),
    AddAgeGroup = Table.AddColumn(
        AddResidenceLabel,
        "age_group",
        each if [AGE] = null then "Unknown" else if [AGE] < 30 then "<30" else if [AGE] < 45 then "30-44" else if [AGE] < 60 then "45-59" else if [AGE] < 75 then "60-74" else "75+",
        type text
    ),
    AddIcuFlag = Table.AddColumn(
        AddAgeGroup,
        "icu_gt_total_flag",
        each if [duration of intensive unit stay] > [DURATION OF STAY] then 1 else 0,
        Int64.Type
    ),
    AddSeason = Table.AddColumn(
        AddIcuFlag,
        "season",
        each
            let m = Date.Month([admission_date]) in
                if m = 12 or m = 1 or m = 2 then "Winter"
                else if m >= 3 and m <= 5 then "Summer"
                else if m >= 6 and m <= 9 then "Monsoon"
                else "Post-Monsoon",
        type text
    ),

    // Remove patient/admission identifiers before loading to report model
    RemoveIdentifiers = Table.RemoveColumns(AddSeason, {"SNO", "MRD No.", "D.O.A", "D.O.D"})
in
    RemoveIdentifiers
